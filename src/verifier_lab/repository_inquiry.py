"""Evidence-bound learning inquiries. No repository execution or runtime claims."""
from __future__ import annotations
import ast
import textwrap

def _arithmetic_value(node, bindings):
    """Evaluate a bounded mathematical expression, not repository bytecode."""
    if isinstance(node, ast.Constant) and type(node.value) is int:
        if abs(node.value) > 1000: raise ValueError("large literal")
        return node.value
    if isinstance(node,ast.Name): return bindings[node.id]
    if isinstance(node,ast.UnaryOp):
        v=_arithmetic_value(node.operand,bindings)
        if isinstance(node.op,ast.UAdd): return v
        if isinstance(node.op,ast.USub): return -v
    if isinstance(node,ast.BinOp):
        a,b=_arithmetic_value(node.left,bindings),_arithmetic_value(node.right,bindings)
        if isinstance(node.op,ast.Add): v=a+b
        elif isinstance(node.op,ast.Sub): v=a-b
        elif isinstance(node.op,ast.Mult): v=a*b
        else: raise ValueError("unsupported operator")
        if abs(v)>10**12: raise ValueError("large result")
        return v
    raise ValueError("not supported arithmetic")

def inquiry(node):
    shape = node.get("shape") or {}
    path, digest = node.get("path"), node.get("sha256")
    observations, questions, examples = [], [], []
    lines = {r["line"]: r for r in shape.get("evidence_lines", [])
             if type(r.get("line")) is int and r.get("text") and not r.get("truncated")}
    def add(kind, text, line):
        if path and digest and line in lines:
            observations.append({"kind":kind, "status":"observed_syntax", "claim":text,
                                 "citation":{"path":path,"sha256":digest,**lines[line]}})
    for p in shape.get("parameters", []):
        add("input", "Recorded parameter: " + p["name"], p["line"])
    for f in shape.get("features", []):
        add("construct", "Recorded construct: " + f["kind"], f["line"])
    for ln in shape.get("return_lines", []):
        add("return", "Explicit return syntax", ln)
    # Interpret only a fully captured Python definition consisting of a single
    # arithmetic return; do not evaluate source or generalize to other bodies.
    start, end = node.get("line"), node.get("end_line")
    snippet = node.get("snippet") or ""
    if (node.get("language") == "python" and node.get("kind") == "function"
        and type(start) is int and type(end) is int and 0 <= end-start <= 11
        and len(snippet.splitlines()) == end-start+1 and len(snippet) <= 4096):
        try:
            tree = ast.parse(textwrap.dedent(snippet))
            fn = tree.body[0]
            if (len(tree.body)==1 and isinstance(fn,ast.FunctionDef)
                and not fn.decorator_list and len(fn.body)==1
                and isinstance(fn.body[0],ast.Return)):
                ret=fn.body[0]; params={a.arg for a in fn.args.posonlyargs+fn.args.args+fn.args.kwonlyargs}
                allowed=(ast.BinOp,ast.UnaryOp,ast.Name,ast.Load,ast.Constant,
                         ast.Add,ast.Sub,ast.Mult,ast.UAdd,ast.USub)
                parts=list(ast.walk(ret.value)) if ret.value is not None else []
                if (parts and len(parts)<=32 and all(isinstance(a,allowed) for a in parts)
                    and all(type(a.value) is int for a in parts if isinstance(a,ast.Constant))
                    and all(a.id in params for a in parts if isinstance(a,ast.Name))):
                    import_names=sorted({a.id for a in parts if isinstance(a,ast.Name)})
                    ln=start+ret.lineno-1
                    add("arithmetic", "For ordinary integer inputs, the written arithmetic expression is " +
                        ast.unparse(ret.value) + ". Referenced parameters: " + (", ".join(import_names) or "none") + ".",ln)
                    if import_names and ln in lines:
                        ordinary={name:2 for name in import_names}
                        alternate=dict(ordinary); alternate[import_names[0]]=3
                        try:
                            values=[{"inputs":v,"mathematical_result":_arithmetic_value(ret.value,v)}
                                    for v in (ordinary,alternate)]
                        except ValueError:
                            values=[]
                        if values:
                            examples.append({"kind":"mathematical_counterfactual","expression":ast.unparse(ret.value),
                                             "cases":values,"changed_input":import_names[0],
                                             "citation":{"path":path,"sha256":digest,**lines[ln]},
                                             "limitation":"Illustrative integer arithmetic only; not execution or proof of intended behavior."})
                        questions.append({"question":"How would changing one referenced input affect the mathematical expression?",
                                          "needed":"Choose ordinary integer values and reason about the expression on paper; no repository execution."})
        except (SyntaxError, IndexError, ValueError, RecursionError):
            pass
    if observations:
        questions.append({"question":"What is actually established by these citations?",
                          "needed":"Separate written syntax from a result observed during execution."})
    if shape.get("features") or shape.get("return_lines"):
        questions.append({"question":"Could a different input produce another outcome?",
                          "needed":"Inspect the relevant expression and conditions; distinguish an example from a general guarantee."})
    if observations:
        questions.append({"question":"Where does an analogy to another familiar concept hold, and where does it break?",
                          "needed":"Map one relationship to a familiar example, identify its assumptions, then give a counterexample where the analogy fails. Similar syntax alone does not establish equivalent behavior."})
    questions.append({"question":"What evidence would change your explanation?",
                      "needed":"A new source revision, documented intended behavior, or independently supplied observations."})
    return {"observations":observations[:20],"questions":questions,"examples":examples,
            "unknowns":["Intended purpose is not established by source alone.",
                        "Actual input values and execution are unobserved.",
                        "Correctness against a separate reference is unestablished."],
            "coverage":"bounded captured source; missing evidence is not evidence of absence"}
