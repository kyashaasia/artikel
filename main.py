import json
import os
import re
import secrets
import subprocess
import sys
from datetime import datetime
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("PROGRAMDATA", str(Path.home()))) / "kyasha-author"
CONFIG_PATH = CONFIG_DIR / "config.json"
CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
REPO = Path(CONFIG["repo_path"])
BRANCH = CONFIG["branch"]
ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def load_articles():
    articles = []
    for path in (REPO / "content" / "articles").glob("*.json"):
        articles.append(json.loads(path.read_text(encoding="utf-8")))
    articles.sort(key=lambda item: item["article_datetime"], reverse=True)
    return articles


def load_article(article_id):
    return json.loads((REPO / "content" / "articles" / (article_id + ".json")).read_text(encoding="utf-8"))


def load_tags():
    return json.loads((REPO / "content" / "tags.json").read_text(encoding="utf-8"))


def save_tags(tags):
    write_json(REPO / "content" / "tags.json", tags)


def random_article_id(existing_ids):
    existing_ids = set(existing_ids)
    while True:
        value = "ar" + "".join(secrets.choice(ALPHABET) for _ in range(10))
        if value not in existing_ids:
            return value


def new_article(articles):
    return {
        "id": random_article_id(item["id"] for item in articles),
        "list_title": "",
        "card_heading": "",
        "article_heading": "",
        "summary": "",
        "card_datetime": datetime.now().strftime("%Y/%m/%d %H:%M"),
        "article_datetime": "",
        "tags": [],
        "body": "",
    }


def replace_refs(text, old_id, new_id):
    text = text.replace("/article/Maintext/" + old_id + ".html", "/article/Maintext/" + new_id + ".html")
    text = text.replace("/article/Title/" + old_id + "title.html", "/article/Title/" + new_id + "title.html")
    text = re.sub(r"/article/" + re.escape(old_id) + r"(?![\w-])", "/article/" + new_id, text)
    text = text.replace("openArticle('" + old_id + "')", "openArticle('" + new_id + "')")
    text = text.replace('openArticle("' + old_id + '")', 'openArticle("' + new_id + '")')
    return text


def save_article(old_id, data):
    article_id = data["id"]
    data["list_title"] = data.get("list_title") or data["card_heading"]
    data["article_heading"] = data.get("article_heading") or data["card_heading"]
    data["article_datetime"] = data.get("article_datetime") or data["card_datetime"]
    source_dir = REPO / "content" / "articles"
    old_path = source_dir / (old_id + ".json")
    new_path = source_dir / (article_id + ".json")
    if old_id and old_id != article_id:
        for path in source_dir.glob("*.json"):
            if path == old_path:
                continue
            source = json.loads(path.read_text(encoding="utf-8"))
            source["body"] = replace_refs(source.get("body", ""), old_id, article_id)
            write_json(path, source)
        data["body"] = replace_refs(data["body"], old_id, article_id)
    write_json(new_path, data)
    if old_id and old_id != article_id and old_path.exists():
        old_path.unlink()
    return article_id


def tag_usage(articles):
    usage = {}
    for article in articles:
        for tag in article["tags"]:
            usage[tag] = usage.get(tag, 0) + 1
    return usage


def prune_tags(nodes, affected, usage):
    kept = []
    for node in nodes:
        node["children"] = prune_tags(node.get("children", []), affected, usage)
        if node["name"] in affected and not node["children"] and usage.get(node["name"], 0) == 0:
            continue
        kept.append(node)
    return kept


def delete_article(article_id):
    path = REPO / "content" / "articles" / (article_id + ".json")
    data = json.loads(path.read_text(encoding="utf-8"))
    path.unlink()
    usage = tag_usage(load_articles())
    tags = prune_tags(load_tags(), set(data.get("tags", [])), usage)
    save_tags(tags)


def publish_changes(message):
    subprocess.check_call(["git", "add", "--", "content"], cwd=REPO)
    changed = subprocess.check_output(["git", "status", "--porcelain"], cwd=REPO, text=True).strip()
    if not changed:
        return False
    subprocess.check_call(["git", "commit", "-m", message], cwd=REPO)
    subprocess.check_call(["git", "push", "-u", "origin", BRANCH], cwd=REPO)
    return True


def open_editor(path):
    subprocess.call([os.environ.get("EDITOR", "notepad"), str(path)])


def usage():
    print("list | new | edit <id> | delete <id> | tags | publish")


def main():
    if len(sys.argv) == 1:
        usage()
        return
    command = sys.argv[1]
    if command == "list":
        for article in load_articles():
            print(article["id"], article["article_datetime"], article["card_heading"], ",".join(article["tags"]))
    elif command == "new":
        data = new_article(load_articles())
        path = REPO / "content" / "articles" / (data["id"] + ".json")
        write_json(path, data)
        print(path)
        open_editor(path)
        new_id = save_article(data["id"], json.loads(path.read_text(encoding="utf-8")))
        print(new_id)
    elif command == "edit":
        old_id = sys.argv[2]
        path = REPO / "content" / "articles" / (old_id + ".json")
        open_editor(path)
        save_article(old_id, json.loads(path.read_text(encoding="utf-8")))
    elif command == "delete":
        delete_article(sys.argv[2])
    elif command == "tags":
        open_editor(REPO / "content" / "tags.json")
    elif command == "publish":
        print(publish_changes("update content"))
    else:
        usage()


if __name__ == "__main__":
    main()
