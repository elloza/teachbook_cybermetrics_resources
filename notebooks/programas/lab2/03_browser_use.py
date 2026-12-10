"""Browser Use example. Run the Colab setup cell first."""

import argparse
import asyncio

import lab2


async def main():
    parser = argparse.ArgumentParser(description="Live FootballSquads with Browser Use")
    parser.add_argument("--clubs", type=int, choices=[1, 2, 20], default=1)
    parser.add_argument("--task", default=lab2.BROWSER_TASK)
    args = parser.parse_args()
    run = await lab2.browser_use(args.task.format(clubs=args.clubs), args.clubs)
    print(run.report)


if __name__ == "__main__":
    asyncio.run(main())
