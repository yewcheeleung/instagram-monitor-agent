import instaloader
import json
import os
import time
import csv
from datetime import datetime
from typing import Dict, List, Any

# =========================================
# CONFIG
# =========================================
TARGET_USERNAME = "___guised"
CHECK_INTERVAL_SECONDS = 1800   # 30 minutes
STATE_FILE = "guised_seen_posts.json"
CSV_FILE = "guised_post_log.csv"
MAX_POSTS_TO_CHECK = 12


# =========================================
# STATE FUNCTIONS
# =========================================
def load_state(filepath: str) -> Dict[str, Any]:
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"seen_shortcodes": []}


def save_state(filepath: str, state: Dict[str, Any]) -> None:
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


# =========================================
# CSV LOGGING
# =========================================
def init_csv(filepath: str) -> None:
    if not os.path.exists(filepath):
        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "detected_time",
                "username",
                "shortcode",
                "post_date_utc",
                "post_type",
                "likes",
                "comments",
                "caption_summary",
                "theme",
                "post_url",
                "image_url"
            ])


def append_to_csv(filepath: str, row: List[Any]) -> None:
    with open(filepath, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(row)


# =========================================
# SIMPLE CAPTION SUMMARY / CLASSIFICATION
# =========================================
def summarize_caption(caption: str, max_len: int = 160) -> str:
    if not caption:
        return "No caption"

    cleaned = " ".join(caption.split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[:max_len] + "..."


def guess_fashion_theme(caption: str) -> str:
    if not caption:
        return "unknown"

    text = caption.lower()

    if any(word in text for word in ["spring", "summer", "autumn", "fall", "winter"]):
        return "seasonal collection"
    if any(word in text for word in ["campaign", "editorial", "shoot", "lookbook"]):
        return "campaign/editorial"
    if any(word in text for word in ["bag", "shoe", "heels", "accessory", "jewellery", "jewelry"]):
        return "accessories"
    if any(word in text for word in ["dress", "jacket", "coat", "denim", "look", "outfit", "style"]):
        return "fashion look"
    if any(word in text for word in ["launch", "drop", "new collection", "available now", "release"]):
        return "product launch"

    return "general fashion"


# =========================================
# INSTAGRAM FETCH
# =========================================
def create_loader() -> instaloader.Instaloader:
    return instaloader.Instaloader(
        download_pictures=False,
        download_videos=False,
        download_video_thumbnails=False,
        download_geotags=False,
        download_comments=False,
        save_metadata=False,
        compress_json=False,
        quiet=True,
    )


def get_latest_posts(username: str, max_posts: int) -> List[Dict[str, Any]]:
    loader = create_loader()
    profile = instaloader.Profile.from_username(loader.context, username)

    posts = []
    for i, post in enumerate(profile.get_posts()):
        if i >= max_posts:
            break

        post_type = "video/reel" if post.is_video else "image/carousel"

        posts.append({
            "shortcode": post.shortcode,
            "date_utc": post.date_utc.isoformat(),
            "caption": post.caption or "",
            "likes": getattr(post, "likes", None),
            "comments": getattr(post, "comments", None),
            "is_video": post.is_video,
            "post_type": post_type,
            "post_url": f"https://www.instagram.com/p/{post.shortcode}/",
            "image_url": post.url,
        })

    return posts


# =========================================
# MONITOR LOGIC
# =========================================
def bootstrap_seen_posts(username: str, state: Dict[str, Any]) -> Dict[str, Any]:
    """
    First run:
    mark current recent posts as already seen,
    so only future posts trigger alerts.
    """
    if state["seen_shortcodes"]:
        return state

    print(f"Bootstrapping @{username}...")
    posts = get_latest_posts(username, MAX_POSTS_TO_CHECK)
    state["seen_shortcodes"] = [post["shortcode"] for post in posts]
    save_state(STATE_FILE, state)

    print("Done. Current recent posts marked as seen.")
    print("From now on, only future new posts will trigger alerts.\n")
    return state


def check_for_new_posts(username: str, state: Dict[str, Any]) -> List[Dict[str, Any]]:
    posts = get_latest_posts(username, MAX_POSTS_TO_CHECK)
    seen = set(state.get("seen_shortcodes", []))

    new_posts = [post for post in posts if post["shortcode"] not in seen]
    new_posts.reverse()

    for post in new_posts:
        state["seen_shortcodes"].append(post["shortcode"])

    return new_posts


def print_post_report(username: str, post: Dict[str, Any]) -> None:
    summary = summarize_caption(post["caption"])
    theme = guess_fashion_theme(post["caption"])

    print("=" * 72)
    print(f"New Instagram post detected for @{username}")
    print(f"Detected at      : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Post date (UTC)  : {post['date_utc']}")
    print(f"Shortcode        : {post['shortcode']}")
    print(f"Type             : {post['post_type']}")
    print(f"Likes            : {post['likes']}")
    print(f"Comments         : {post['comments']}")
    print(f"Theme            : {theme}")
    print(f"Summary          : {summary}")
    print(f"Post URL         : {post['post_url']}")
    print(f"Image URL        : {post['image_url']}")
    print("=" * 72)
    print()


def log_post_to_csv(username: str, post: Dict[str, Any]) -> None:
    summary = summarize_caption(post["caption"])
    theme = guess_fashion_theme(post["caption"])

    append_to_csv(CSV_FILE, [
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        username,
        post["shortcode"],
        post["date_utc"],
        post["post_type"],
        post["likes"],
        post["comments"],
        summary,
        theme,
        post["post_url"],
        post["image_url"],
    ])


def run_monitor() -> None:
    username = TARGET_USERNAME.strip().lstrip("@")

    init_csv(CSV_FILE)

    state = load_state(STATE_FILE)
    state = bootstrap_seen_posts(username, state)

    print(f"Monitoring @{username}")
    print(f"Checking every {CHECK_INTERVAL_SECONDS} seconds...\n")

    while True:
        try:
            new_posts = check_for_new_posts(username, state)

            if new_posts:
                for post in new_posts:
                    print_post_report(username, post)
                    log_post_to_csv(username, post)

                save_state(STATE_FILE, state)
            else:
                print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] No new posts for @{username}")

        except Exception as e:
            print(f"[ERROR] {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} - {e}")

        time.sleep(CHECK_INTERVAL_SECONDS)


if __name__ == "__main__":
    run_monitor()