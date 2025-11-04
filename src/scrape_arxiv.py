import trafilatura, os, json
from tqdm import tqdm


def scrape_arxiv(num_papers=5, out_file="arxiv_clean.json"):
    print("📘 Starting arXiv scraping...")
    urls = [
        "https://arxiv.org/abs/2402.02413",
        "https://arxiv.org/abs/2402.03055",
        "https://arxiv.org/abs/2402.06740",
        "https://arxiv.org/abs/2402.08888",
        "https://arxiv.org/abs/2402.09777"
    ]
    papers = []

    for url in urls:
        downloaded = trafilatura.fetch_url(url)
        text = trafilatura.extract(downloaded)
        if text:
            papers.append({"url": url, "text": text})
            print(f"✅ Extracted from: {url[:50]}...")

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(papers, f, indent=2, ensure_ascii=False)

    print(f"\n🎉 Done! Saved {len(papers)} papers to {out_file}")

if __name__ == "__main__":
    scrape_arxiv()
