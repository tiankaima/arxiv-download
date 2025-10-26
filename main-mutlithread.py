from tqdm import tqdm
import os
import argparse
import json
import time
import logging
import datetime
from queue import Queue
from threading import Thread
import threading

import arxiv


def _serialize_for_json(v):
    # convert datetimes/dates to ISO strings; leave other values as-is
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.isoformat()
    return v


# Use a logging handler that writes via tqdm.write to avoid corrupting tqdm bars.
class TqdmLoggingHandler(logging.Handler):
    def emit(self, record):
        try:
            msg = self.format(record)
            tqdm.write(msg)
            self.flush()
        except Exception:
            self.handleError(record)


logger = logging.getLogger()
logger.setLevel(logging.INFO)
handler = TqdmLoggingHandler()
handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
logger.addHandler(handler)


def process_paper(paper, out_pdf, out_abs, out_meta, no_pdf, pbar):
    """
    Process a single paper: download PDF, save abstract, and save metadata.
    """
    paper_id = paper.get_short_id()

    pdf_path = os.path.join(out_pdf, f"{paper_id}.pdf")
    abs_path = os.path.join(out_abs, f"{paper_id}.txt")
    meta_path = os.path.join(out_meta, f"{paper_id}.json")

    # write abstract + title + authors (UTF-8)
    if not os.path.exists(abs_path):
        try:
            with open(abs_path, "w", encoding="utf-8", errors="replace") as f:
                f.write(paper.title + "\n\n")
                authors = ", ".join([getattr(a, "name", str(a)) for a in paper.authors])
                f.write("Authors: " + authors + "\n\n")
                f.write(paper.summary or "")
                logging.info(f"Wrote abstract for {paper_id}")
        except Exception as e:
            logging.warning(f"Failed to write abstract for {paper_id}: {e}")

    # save metadata JSON
    if not os.path.exists(meta_path):
        meta = {
            "paper_id": paper_id,
            "title": paper.title,
            "authors": [getattr(a, "name", str(a)) for a in paper.authors],
            "summary": paper.summary,
            "pdf_url": getattr(paper, "pdf_url", None),
            "entry_id": getattr(paper, "entry_id", None),
            "published": _serialize_for_json(getattr(paper, "published", None)),
            "updated": _serialize_for_json(getattr(paper, "updated", None)),
            "categories": getattr(paper, "categories", None),
        }
        try:
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
            logging.info(f"Wrote metadata for {paper_id}")
        except Exception as e:
            logging.warning(f"Failed to write metadata for {paper_id}: {e}")

    # download PDF with a few retries unless disabled
    if not no_pdf and not os.path.exists(pdf_path):
        try:
            paper.download_pdf(dirpath=out_pdf, filename=f"{paper_id}.pdf")
            logging.info(f"Downloaded PDF for {paper_id}")
        except Exception as e:
            logging.warning(f"PDF download failed for {paper_id}: {e}.")

    # Update progress bar
    if pbar:
        pbar.update(1)
        pbar.set_postfix({"paper_id": paper_id})


def consumer_worker(queue, out_pdf, out_abs, out_meta, no_pdf, pbar):
    """
    Consumer thread that processes papers from the queue.
    """
    while True:
        paper = queue.get()
        if paper is None:  # Poison pill to stop the worker
            queue.task_done()
            break

        try:
            process_paper(paper, out_pdf, out_abs, out_meta, no_pdf, pbar)
        except Exception as e:
            logging.error(f"Error processing paper: {e}")
        finally:
            queue.task_done()


def main():
    parser = argparse.ArgumentParser(
        description="Download arXiv PDFs, abstracts, and metadata."
    )
    parser.add_argument(
        "--query",
        "-q",
        default=None,
        help="arXiv search query (defaults to prompt or a sensible default).",
    )
    parser.add_argument(
        "--max-results",
        "-n",
        type=int,
        default=None,
        help="Maximum number of results to fetch (default: all returned).",
    )
    parser.add_argument(
        "--delay",
        "-d",
        type=float,
        default=0.0,
        help="Seconds to wait between processing each paper (politeness).",
    )
    parser.add_argument(
        "--no-pdf",
        action="store_true",
        help="Do not download PDFs, only save abstracts and metadata.",
    )
    parser.add_argument(
        "--threads",
        "-t",
        type=int,
        default=4,
        help="Number of worker threads for downloading (default: 4).",
    )
    args = parser.parse_args()

    out_pdf = "./downloads/pdf"
    out_abs = "./downloads/abs"
    out_meta = "./downloads/meta"
    os.makedirs(out_pdf, exist_ok=True)
    os.makedirs(out_abs, exist_ok=True)
    os.makedirs(out_meta, exist_ok=True)

    if args.query:
        search_query = args.query.strip()
    else:
        try:
            search_query = input("Enter your search query for arXiv: ").strip()
        except EOFError:
            search_query = ""
        if not search_query:
            search_query = "all:3D Gaussian Splatting"

    search = arxiv.Search(
        query=search_query,
        sort_by=arxiv.SortCriterion.Relevance,
        max_results=args.max_results,
    )

    client = arxiv.Client()

    results = client.results(search)

    # Create a queue for the producer-consumer model
    paper_queue = Queue(maxsize=args.threads * 2)

    # Create progress bar
    pbar = tqdm(desc="Processing papers", total=args.max_results)

    # Start consumer threads
    threads = []
    for i in range(args.threads):
        t = Thread(
            target=consumer_worker,
            args=(paper_queue, out_pdf, out_abs, out_meta, args.no_pdf, pbar),
            name=f"Worker-{i}",
        )
        t.start()
        threads.append(t)

    # Producer: fetch papers and add to queue
    try:
        for paper in results:
            paper_queue.put(paper)
            if args.delay and args.delay > 0:
                time.sleep(args.delay)
    finally:
        # Send poison pills to stop all workers
        for _ in range(args.threads):
            paper_queue.put(None)

        # Wait for all tasks to complete
        paper_queue.join()

        # Wait for all threads to finish
        for t in threads:
            t.join()

        # Close progress bar
        pbar.close()

        logging.info("All papers processed successfully.")


if __name__ == "__main__":
    main()
