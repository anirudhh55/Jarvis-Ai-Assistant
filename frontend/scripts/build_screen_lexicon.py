"""Build the Screen Explainer lexicon from the official WordNet 3.0 archive.

Usage: python scripts/build_screen_lexicon.py WordNet-3.0.tar.gz
Source: https://wordnetcode.princeton.edu/3.0/WordNet-3.0.tar.gz
"""

import argparse
from collections import defaultdict
import json
from pathlib import Path, PurePosixPath
import re
import tarfile

WORD = re.compile(r"[a-z][a-z'-]{2,35}\Z")
PARTS = {"1": "noun", "2": "verb", "3": "adj", "4": "adv", "5": "adj"}
PLAIN_DEFINITIONS = {
    "heuristic": "A practical shortcut for making a decision or solving a problem when an exact answer would take too long.",
    "latency": "The delay between an action and the start of its response.",
    "photosynthesis": "The process plants and some other organisms use to turn light, water, and carbon dioxide into sugars.",
}


def build(archive_path: Path) -> dict:
    with tarfile.open(archive_path, "r:gz") as archive:
        members = {PurePosixPath(member.name).name: member for member in archive.getmembers() if member.isfile()}

        def read(name: str) -> str:
            with archive.extractfile(members[name]) as source:
                return source.read().decode("utf-8", errors="replace")

        glosses = {}
        for part in set(PARTS.values()):
            for line in read(f"data.{part}").splitlines():
                fields, separator, gloss = line.partition("|")
                if not separator or not fields[:8].isdigit():
                    continue
                definition = " ".join(gloss.split('; "', 1)[0].split()).strip(' ;')
                if 8 <= len(definition) <= 195 and definition[0].isalpha():
                    sentence = definition[0].upper() + definition[1:]
                    glosses[part, fields[:8]] = sentence if sentence[-1] in ".!?" else f"{sentence}."

        senses = defaultdict(dict)
        for line in read("index.sense").splitlines():
            key, offset, _, frequency = line.split()
            word, _, sense = key.partition("%")
            if WORD.fullmatch(word):
                senses[word][PARTS[sense[0]], offset] = int(frequency)

        candidates = []
        for word, synsets in senses.items():
            if len(synsets) == 1:
                synset, frequency = next(iter(synsets.items()))
                if synset in glosses:
                    candidates.append((-frequency, len(word), word, glosses[synset]))
        definitions = {word: gloss for _, _, word, gloss in sorted(candidates)[:8000]}
        definitions.update(PLAIN_DEFINITIONS)

        inflections = defaultdict(set)
        for part in set(PARTS.values()):
            for line in read(f"{part}.exc").splitlines():
                word, *lemmas = line.split()
                if WORD.fullmatch(word):
                    inflections[word].update(lemmas)
        for word, lemmas in inflections.items():
            if word not in senses and word not in definitions and len(lemmas) == 1:
                lemma = next(iter(lemmas))
                if lemma in definitions:
                    definitions[word] = definitions[lemma]

        return {
            "source": "Princeton University WordNet 3.0, filtered for unambiguous entries and supplemented with a few plain-language definitions.",
            "license": read("LICENSE"),
            "definitions": dict(sorted(definitions.items())),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    output = Path(__file__).resolve().parents[1] / "public" / "screen-words.json"
    data = build(args.archive)
    output.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(data['definitions']):,} definitions and aliases in {output.stat().st_size:,} bytes.")
