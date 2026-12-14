"""A tiny helper for the generated markdown reports in docs/: every line is printed
and also kept, so the report on disk shows exactly what the script printed."""
import pandas as pd


class Report:
    def __init__(self):
        self.lines = []

    def line(self, text=""):
        print(text)
        self.lines.append(text)

    def table(self, df):
        """A small DataFrame (index included) as a markdown table, followed by a blank line."""
        cols = [df.index.name or ""] + list(df.columns)
        self.line("| " + " | ".join(str(c) for c in cols) + " |")
        self.line("|" + "---|" * len(cols))
        for idx, row in df.iterrows():
            self.line("| " + " | ".join([str(idx)] + [str(v) for v in row]) + " |")
        self.line()

    def save(self, path):
        path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def pct(x, digits=1):
    return "-" if pd.isna(x) else f"{100 * x:.{digits}f}%"


def p_value(p):
    return "<0.001" if p < 0.001 else f"{p:.3f}"
