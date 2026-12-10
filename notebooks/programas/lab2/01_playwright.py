"""Playwright example. Run the Colab setup cell first."""

import argparse
import asyncio

import lab2


async def open_page(page, url):
    response = await page.goto(url, wait_until="domcontentloaded")
    return response, await page.content()


async def main():
    parser = argparse.ArgumentParser(description="Live FootballSquads with Playwright")
    parser.add_argument("--clubs", type=int, choices=[1, 2, 20], default=1)
    args = parser.parse_args()
    run = await lab2.playwright(open_page, args.clubs)
    print(run.report)


if __name__ == "__main__":
    asyncio.run(main())
