"""
Markdown -> HTML Compiler
Lab 6: GUI that shows every step of the compiler and its result

    python gui.py

Left : write (or open) Markdown, then press "Compile"
Right: one tab for every phase of the compiler
       1 Tokens | 2 Tree (parse tree) | 3 Semantic (symbol table + warnings) |
       4 IR Code (intermediate code) | 5 Optimize | 6 HTML | Prefix (+ derivation) | LL(1)
"""

import contextlib
import io
import os
import tempfile
import tkinter as tk
import webbrowser
from tkinter import filedialog, ttk

from lexer import Lexer
from parser import Parser
from semantic import analyze, show_symbols
from generator import generate, save, to_prefix, leftmost_derivation
import intermediate

FONT = ("Consolas", 11)
TABS = ["1 Tokens", "2 Tree", "3 Semantic", "4 IR Code",
        "5 Optimize", "6 HTML", "Prefix", "LL(1)"]


def captured(function, *args):
    """Runs a function that prints, and returns what it printed as text."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        function(*args)
    return buffer.getvalue()


def tree_text(node, prefix="", is_last=True, is_root=True):
    """The AST drawn as a tree (same style as main.py --tree)."""
    kind = node["type"]
    if kind == "Heading":
        label = f"Heading (level {node['level']})"
    elif kind in ("Text", "Bold", "Italic", "Code"):
        label = f'{kind}: "{node["value"]}"'
    elif kind == "Link":
        label = f'Link: text="{node["text"]}" url="{node["url"]}"'
    elif kind == "Image":
        label = f'Image: alt="{node["alt"]}" url="{node["url"]}"'
    else:
        label = kind

    if is_root:
        lines, child_prefix = [label], ""
    else:
        lines = [prefix + ("└── " if is_last else "├── ") + label]
        child_prefix = prefix + ("    " if is_last else "│   ")

    children = node.get("children", node.get("items", []))
    for i, child in enumerate(children):
        lines += tree_text(child, child_prefix, i == len(children) - 1, False)
    return lines


def run_compiler(source, base_dir="."):
    """Runs every phase and returns {tab name: text}, plus the HTML page.
    Stops at the first phase that fails and shows the error in that tab."""
    results = {name: "" for name in TABS}
    page = None
    status = "Compilation successful"

    try:
        # Phase 1: Lexical Analysis
        tokens = Lexer(source).tokenize()
        results["1 Tokens"] = (f"{'#':<4}{'TYPE':<10}{'LEXEME':<30}LINE:COL\n" + "-" * 55 + "\n"
                                + "\n".join(f"{i:<4}{t.type:<10}{t.lexeme!r:<30}{t.line}:{t.col}"
                                            for i, t in enumerate(tokens, 1)))

        # Phase 2: Syntax Analysis
        try:
            ast = Parser(tokens).parse()
        except SyntaxError as error:
            results["2 Tree"] = f"SYNTAX ERROR\n\n{error}"
            return results, None, f"Syntax error: {error}"
        results["2 Tree"] = "\n".join(tree_text(ast))

        # Phase 3: Semantic Analysis + Symbol Table
        warnings, symbols = analyze(ast, base_dir)
        results["3 Semantic"] = ("SYMBOL TABLE\n\n" + captured(show_symbols, symbols)
                                  + f"\nSEMANTIC WARNINGS ({len(warnings)})\n\n"
                                  + ("\n".join(warnings) if warnings else "No warnings."))

        # Phase 4: Intermediate Code
        ir = intermediate.generate_intermediate(ast)
        results["4 IR Code"] = (f"{len(ir)} instructions\n\n"
                                           + captured(intermediate.show_code, ir))

        # Phase 5: Code Optimization
        optimized, changes = intermediate.optimize(ir)
        results["5 Optimize"] = (f"CHANGES ({len(changes)})\n\n"
                                      + ("\n".join(changes) if changes else "Nothing to optimize.")
                                      + f"\n\nOPTIMIZED CODE: {len(ir)} -> {len(optimized)} instructions\n\n"
                                      + captured(intermediate.show_code, optimized))

        # Phase 6: Code Generation
        page = generate(ast)
        results["6 HTML"] = (intermediate.generate_html(optimized)
                              + "\n" + "-" * 55 + "\nFULL PAGE\n" + "-" * 55 + "\n" + page)

        # Extra: prefix notation and leftmost derivation
        steps = leftmost_derivation(ast)
        results["Prefix"] = ("PREFIX (POLISH) NOTATION\n\n" + to_prefix(ast)
                                          + "\n\nLEFTMOST DERIVATION\n\n"
                                          + "\n".join(f"=> {form}" if rule else form
                                                      for rule, form in steps))
        if warnings:
            status = f"Compilation successful ({len(warnings)} warnings)"

    except Exception as error:                    # any other problem: show it, don't crash
        status = f"Error: {error}"

    return results, page, status


def ll1_text():
    try:
        import ll1
    except ImportError:
        return "ll1.py is not in the project folder."
    return captured(ll1.main)


# ===============================================================
# The window
# ===============================================================
class CompilerGUI:
    def __init__(self, root):
        self.root = root
        self.page = None
        self.folder = os.getcwd()
        root.title("Markdown → HTML Compiler")
        root.geometry("1250x720")

        # ---- top buttons ----
        bar = ttk.Frame(root, padding=6)
        bar.pack(fill="x")
        ttk.Button(bar, text="📂 Open .md", command=self.open_file).pack(side="left")
        ttk.Button(bar, text="▶ Compile", command=self.compile).pack(side="left", padx=6)
        ttk.Button(bar, text="🌐 Open in browser", command=self.open_browser).pack(side="left")
        ttk.Button(bar, text="💾 Save index.html", command=self.save_html).pack(side="left", padx=6)
        self.status = ttk.Label(bar, text="Write Markdown on the left, then press Compile")
        self.status.pack(side="left", padx=12)

        # ---- left: source, right: tabs ----
        panes = ttk.PanedWindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        left = ttk.LabelFrame(panes, text="Markdown source", padding=4)
        self.source = tk.Text(left, font=FONT, wrap="word", undo=True)
        self.source.pack(fill="both", expand=True)
        panes.add(left, weight=2)

        self.tabs = ttk.Notebook(panes)
        self.outputs = {}
        for name in TABS:
            frame = ttk.Frame(self.tabs)
            text = tk.Text(frame, font=FONT, wrap="none", state="disabled")
            y = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
            x = ttk.Scrollbar(frame, orient="horizontal", command=text.xview)
            text.configure(yscrollcommand=y.set, xscrollcommand=x.set)
            y.pack(side="right", fill="y")
            x.pack(side="bottom", fill="x")
            text.pack(fill="both", expand=True)
            self.tabs.add(frame, text=name)
            self.outputs[name] = text
        panes.add(self.tabs, weight=3)

        if os.path.exists("input.md"):
            with open("input.md", encoding="utf-8") as file:
                self.source.insert("1.0", file.read())

    def show(self, name, text):
        box = self.outputs[name]
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", text)
        box.configure(state="disabled")

    def compile(self):
        source = self.source.get("1.0", "end-1c")
        results, self.page, status = run_compiler(source, self.folder)
        for name, text in results.items():
            self.show(name, text)
        self.show("LL(1)", ll1_text())
        self.status.configure(text=status,
                              foreground="red" if "rror" in status else "green")
        # jump to the tab of the error, otherwise to the HTML result
        if status.startswith("Syntax error"):
            self.tabs.select(1)
        elif self.page:
            self.tabs.select(5)

    def open_file(self):
        path = filedialog.askopenfilename(filetypes=[("Markdown", "*.md"), ("All files", "*.*")])
        if path:
            with open(path, encoding="utf-8") as file:
                self.source.delete("1.0", "end")
                self.source.insert("1.0", file.read())
            self.folder = os.path.dirname(path)
            self.compile()

    def open_browser(self):
        if not self.page:
            self.compile()
        if self.page:
            path = os.path.join(tempfile.gettempdir(), "markdown_compiler_preview.html")
            save(self.page, path)
            webbrowser.open("file://" + path)

    def save_html(self):
        if self.page:
            save(self.page, "index.html")
            self.status.configure(text="Saved index.html", foreground="green")


if __name__ == "__main__":
    window = tk.Tk()
    CompilerGUI(window)
    window.mainloop()
