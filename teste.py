from simple_research_crew import SimpleResearchCrew


def main():
    topic = """
    Transformer architectures for long-context language modeling,
    with particular interest in techniques published recently.
    """

    result = SimpleResearchCrew().run(topic)

    print("\n")
    print("=" * 80)
    print("FINAL RESULT")
    print("=" * 80)
    print(result)


if __name__ == "__main__":
    main()