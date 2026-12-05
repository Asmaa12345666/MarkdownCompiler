"""
Markdown -> HTML Compiler
Lab 5: Intermediate Code Generation, Code Optimization, Code Generation

    AST  ->  Intermediate Code  ->  Optimized Intermediate Code  ->  HTML

1) Intermediate Code Generation
   The tree (AST) is flattened into a simple LINEAR list of instructions,
   like three-address code. Each instruction is (op, arg1, arg2):

       BEGIN  tag   attrs      open a tag      e.g.  BEGIN h1 id="section-1"
       EMIT   text             output text     e.g.  EMIT "Hello"
       END    tag              close a tag     e.g.  END h1
       SINGLE tag   attrs      tag with no end e.g.  SINGLE hr / SINGLE img

2) Code Optimization (on the intermediate code, repeated until nothing changes)
   Rule 1  Dead code elimination : EMIT ""                     -> removed
   Rule 2  Dead code elimination : BEGIN x  then  END x         -> removed (empty tag)
   Rule 3  Peephole              : END x  then  BEGIN x         -> removed (b, i, code)
           <b>a</b><b>b</b>  becomes  <b>ab</b>
   Rule 4  Folding               : EMIT "a"  then  EMIT "b"     -> EMIT "ab"

3) Code Generation
   Every instruction is translated to HTML, then put inside the full page.
"""

import html

BEGIN, END, EMIT, SINGLE = "BEGIN", "END", "EMIT", "SINGLE"
INLINE_TAGS = ("b", "i", "code")          # safe to join when they touch


# ===============================================================
# 1) Intermediate Code Generation
# ===============================================================
class IntermediateCodeGenerator:
    def __init__(self):
        self.code = []

    def emit(self, op, arg1="", arg2=""):
        self.code.append((op, arg1, arg2))

    def generate(self, ast):
        for block in ast["children"]:
            self.block(block)
        return self.code

    def block(self, node):
        kind = node["type"]

        if kind == "Heading":
            tag = f"h{min(node['level'], 6)}"
            attrs = f'id="{node["id"]}"' if "id" in node else ""
            self.emit(BEGIN, tag, attrs)
            self.inline(node["children"])
            self.emit(END, tag)

        elif kind == "Paragraph":
            self.emit(BEGIN, "p")
            self.inline(node["children"])
            self.emit(END, "p")

        elif kind == "HorizontalRule":
            self.emit(SINGLE, "hr")

        elif kind == "Blockquote":
            self.emit(BEGIN, "blockquote")
            for child in node["children"]:
                self.block(child)
            self.emit(END, "blockquote")

        elif kind == "List":
            self.emit(BEGIN, "ul")
            for item in node["items"]:
                self.emit(BEGIN, "li")
                self.inline(item["children"])
                self.emit(END, "li")
            self.emit(END, "ul")

        else:
            raise ValueError(f"Unknown node type: {kind}")

    def inline(self, children):
        tags = {"Bold": "b", "Italic": "i", "Code": "code"}
        for child in children:
            kind = child["type"]
            if kind == "Text":
                self.emit(EMIT, child["value"])
            elif kind in tags:
                self.emit(BEGIN, tags[kind])
                self.emit(EMIT, child["value"])
                self.emit(END, tags[kind])
            elif kind == "Link":
                self.emit(BEGIN, "a", f'href="{html.escape(child["url"], quote=True)}"')
                self.emit(EMIT, child["text"])
                self.emit(END, "a")
            elif kind == "Image":
                self.emit(SINGLE, "img",
                          f'src="{html.escape(child["url"], quote=True)}" '
                          f'alt="{html.escape(child["alt"], quote=True)}"')
            else:
                raise ValueError(f"Unknown node type: {kind}")


def generate_intermediate(ast):
    return IntermediateCodeGenerator().generate(ast)


def show_code(code):
    """Prints the intermediate code with line numbers."""
    for i, (op, arg1, arg2) in enumerate(code, 1):
        if op == EMIT:
            print(f"{i:>3}  {op:<7}{arg1!r}")
        else:
            print(f"{i:>3}  {op:<7}{arg1:<11}{arg2}".rstrip())


# ===============================================================
# 2) Code Optimization
# ===============================================================
def optimize(code):
    """Returns (optimized_code, changes). The input list is not changed."""
    code = list(code)
    changes = []
    changed = True

    while changed:                       # repeat until no rule can be applied
        changed = False
        result = []
        for instr in code:
            op, arg1, _ = instr

            # Rule 1: EMIT "" does nothing
            if op == EMIT and arg1 == "":
                changes.append('Rule 1 (dead code): removed EMIT ""')
                changed = True
                continue

            if result:
                prev_op, prev_arg1, _ = result[-1]

                # Rule 2: BEGIN x directly followed by END x is an empty tag
                if op == END and prev_op == BEGIN and prev_arg1 == arg1:
                    result.pop()
                    changes.append(f"Rule 2 (dead code): removed empty <{arg1}></{arg1}>")
                    changed = True
                    continue

                # Rule 3: END x directly followed by BEGIN x -> join the two tags
                if op == BEGIN and prev_op == END and prev_arg1 == arg1 \
                        and arg1 in INLINE_TAGS:
                    result.pop()
                    changes.append(f"Rule 3 (peephole): joined </{arg1}><{arg1}>")
                    changed = True
                    continue

                # Rule 4: two EMITs in a row -> one EMIT
                if op == EMIT and prev_op == EMIT:
                    result[-1] = (EMIT, prev_arg1 + arg1, "")
                    changes.append(f"Rule 4 (folding): EMIT {prev_arg1!r} + EMIT {arg1!r}")
                    changed = True
                    continue

            result.append(instr)
        code = result

    return code, changes


# ===============================================================
# 3) Code Generation (intermediate code -> HTML)
# ===============================================================
BLOCK_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6", "p", "blockquote", "ul", "li", "hr")


def generate_html(code):
    """Translates every instruction to HTML. Returns the <body> content."""
    out = ""
    for op, arg1, arg2 in code:
        attrs = f" {arg2}" if arg2 else ""
        if op == BEGIN:
            out += f"<{arg1}{attrs}>"
        elif op == END:
            out += f"</{arg1}>"
            if arg1 in BLOCK_TAGS:
                out += "\n"
        elif op == SINGLE:
            out += f"<{arg1}{attrs}>" + ("\n" if arg1 in BLOCK_TAGS else "")
        elif op == EMIT:
            out += html.escape(arg1)
    return out


def generate_page(code):
    """Full HTML page, using the same page style as generator.py."""
    from generator import page, CSS
    body = "".join(f"    {line}\n" for line in generate_html(code).splitlines())
    return page("Markdown Compiler", CSS, body)


# Quick test: python intermediate.py file.md
if __name__ == "__main__":
    import sys
    from lexer import Lexer
    from parser import Parser

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    filename = sys.argv[1] if len(sys.argv) > 1 else "input.md"
    with open(filename, encoding="utf-8") as file:
        tree = Parser(Lexer(file.read()).tokenize()).parse()

    ir = generate_intermediate(tree)
    print(f"=== 1) INTERMEDIATE CODE ({len(ir)} instructions) ===")
    show_code(ir)

    better, done = optimize(ir)
    print(f"\n=== 2) OPTIMIZATION ({len(done)} changes) ===")
    print("\n".join(done) if done else "Nothing to optimize.")
    print(f"\n=== OPTIMIZED INTERMEDIATE CODE ({len(better)} instructions) ===")
    show_code(better)

    print("\n=== 3) GENERATED HTML ===")
    print(generate_html(better))
