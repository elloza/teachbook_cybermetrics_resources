"""Crawl4AI example. Run the Colab setup cell first."""

import argparse
import asyncio

import lab2


async def main():
    parser = argparse.ArgumentParser(description="Live FootballSquads with Crawl4AI")
    parser.add_argument("--clubs", type=int, choices=[1, 2, 20], default=1)
    parser.add_argument("--task", default=lab2.CRAWL_TASK)
    parser.add_argument("--css-only", action="store_true", help="Run the full CSS extraction without a GPU")
    parser.add_argument("--model", default=lab2.CRAWL_MODEL, choices=[lab2.CRAWL_MODEL, lab2.ABLITERATED])
    args = parser.parse_args()
    run, sample = await lab2.crawl4ai(None if args.css_only else args.task, args.clubs, model=args.model)
    print(run.report)
    if sample is not None:
        print(sample.to_string(index=False))


if __name__ == "__main__":
    asyncio.run(main())
