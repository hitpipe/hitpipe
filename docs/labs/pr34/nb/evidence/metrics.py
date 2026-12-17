"""Measure the two HIT-163 fragments at the pinned baseline with Radon 6.0.1."""

import ast
import subprocess
from math import log2
from textwrap import dedent

from radon.complexity import cc_visit
from radon.metrics import h_visit

BASELINE = "e8f6415dc30169de18b9c971d440f790eb6da583"
SOURCE = "deploy/edu/provider-demo/school_stripe_ingress.py"


def main():
    source = subprocess.check_output(["git", "show", f"{BASELINE}:{SOURCE}"], text=True)
    module = ast.parse(source)
    print(f"Baseline: {BASELINE}")
    print("Fragments: IntakeBinding.deliver; make_server.Handler.handle_route")
    for name in ("deliver", "handle_route"):
        node, = (
            child for child in ast.walk(module)
            if isinstance(child, ast.FunctionDef) and child.name == name
        )
        fragment = dedent("\n".join(source.splitlines()[node.lineno - 1:node.end_lineno]))
        cc = cc_visit(fragment)[0].complexity
        h = h_visit(fragment).total
        print(f"{name} lines {node.lineno}-{node.end_lineno}: CC={cc}")
        print(f"  n1={h.h1} n2={h.h2} N1={h.N1} N2={h.N2} n={h.vocabulary} N={h.length}")
        print(f"  V={h.volume:.3f} D={h.difficulty:.3f} E={h.effort:.3f} B_method={h.volume / 3000:.4f}")
        if name == "deliver":
            volume = (h.N1 + h.N2) * log2(h.h1 + h.h2)
            print(f"  Manual check: ({h.N1} + {h.N2}) * log2({h.h1} + {h.h2}) = {volume:.3f}")


if __name__ == "__main__":
    main()
