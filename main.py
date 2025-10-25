import arxiv
from tqdm import tqdm
import os


def main():
    os.makedirs("./downloads/pdf", exist_ok=True)
    os.makedirs("./downloads/abs", exist_ok=True)

    search_query = input("Enter your search query for arXiv: ").strip()
    if not search_query:
        search_query = "3D Gaussian Splatting"

    search = arxiv.Search(
        query=search_query,
        sort_by=arxiv.SortCriterion.SubmittedDate,
    )

    client = arxiv.Client()
    for paper in tqdm(
        client.results(search),
        desc="Fetching results",
        unit="result",
    ):
        paper_id = paper.get_short_id()

        if not os.path.exists(f"./downloads/pdf/{paper_id}.pdf"):
            paper.download_pdf(
                dirpath="./downloads/pdf",
                filename=f"{paper_id}.pdf",
            )

        if not os.path.exists(f"./downloads/abs/{paper_id}.txt"):
            with open(f"./downloads/abs/{paper_id}.txt", "w") as f:
                f.write(paper.summary)


if __name__ == "__main__":
    main()
