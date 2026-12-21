"""
Compara a saída do `unittest` com a lista de falhas conhecidas (tests/known_failures.txt).

    python -m unittest discover -s tests -t . > saida.txt 2>&1
    python scripts/check_known_failures.py saida.txt

Sai com código 1 se houver falha NOVA (fora da lista). Falha conhecida que passou a passar é só avisada:
remova-a de tests/known_failures.txt para o CI voltar a protegê-la. Para regerar a lista, rode com --update.
"""
import re
import sys
from pathlib import Path

KNOWN = Path(__file__).resolve().parent.parent / "tests" / "known_failures.txt"
LINE = re.compile(r"^(FAIL|ERROR): .+\(.+\)\s*$")


def failures(text: str) -> set[str]:
    return {l.strip() for l in text.splitlines() if LINE.match(l)}


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    text = Path(args[0]).read_text(encoding="utf-8", errors="replace")
    if "Ran " not in text:
        print("A saída não parece ser do unittest (nenhuma linha 'Ran N tests'). O CI não rodou a suíte?")
        return 2
    current = failures(text)
    if "--update" in argv:
        KNOWN.write_text("\n".join(sorted(current)) + "\n", encoding="utf-8")
        print(f"{len(current)} falhas gravadas em {KNOWN}")
        return 0
    known = {l.strip() for l in KNOWN.read_text(encoding="utf-8").splitlines() if l.strip()}
    new, fixed = sorted(current - known), sorted(known - current)
    print(f"Falhas atuais: {len(current)} | conhecidas: {len(known)} | novas: {len(new)} | corrigidas: {len(fixed)}")
    if fixed:
        print("\nCorrigidas (remova de tests/known_failures.txt):")
        print("\n".join(f"  {f}" for f in fixed))
    if new:
        print("\nFALHAS NOVAS:")
        print("\n".join(f"  {f}" for f in new))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
