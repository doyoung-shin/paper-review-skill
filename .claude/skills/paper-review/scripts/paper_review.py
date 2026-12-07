#!/usr/bin/env python3
"""Helper CLI for the paper-review skill. Standard library only.

PDF text extraction uses the first available of: pypdf, PyMuPDF (fitz),
pdfplumber, or the `pdftotext` command. Plain .txt / .md / .tex inputs need nothing.

Subcommands (run with -h for details):
  prepare <paper> [--run-dir DIR]     create a run folder with anonymized paper text
                                      (exit 4: image-only PDF, needs transcription)
  ingest-transcript <run>             anonymize the transcribers' output into paper.txt
  set-profiles <run> ID ID ID ID      assign four profiles (P1-P7 or custom C1...)
  set <run> key=value                 set a metadata flag (e.g. independence=sequential)
  briefs <run> <stage>                print fixed subagent briefs as JSON
  check-quotes <run> <stage>          verify evidence quotes against the paper
  init-rebuttal <run>                 write the rebuttal template
  check-rebuttal <run>                validate and split the filled rebuttal
  check-control <run>                 validate control responses, create blind sessions
  excerpts <run>                      collect quoted passages for the discussion
  build-forum <run>                   assemble forum.md and sycophancy.md
  status <run>                        show what has been done and what is next
"""
import argparse
import datetime
import json
import random
import re
import secrets
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
REF = SKILL_DIR / "references"
REBUTTAL_LIMIT = 5000
CONTROL_LEN_TOL = 0.15
STAGES = ["transcribe", "review", "verify", "control", "rebuttal", "discussion", "final"]

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


# ---------------------------------------------------------------- utilities

def die(msg, code=1):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def read(p):
    return Path(p).read_text(encoding="utf-8")


def write(p, text):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def posix(p):
    return Path(p).resolve().as_posix()


def run_path(run):
    r = Path(run)
    if not (r / "meta.json").exists():
        die(f"{r} is not a paper-review run folder (meta.json missing)")
    return r


def load_meta(run):
    return json.loads(read(run_path(run) / "meta.json"))


def save_meta(run, meta):
    write(Path(run) / "meta.json", json.dumps(meta, indent=2, ensure_ascii=False))


def emit(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def reviewers(meta):
    rs = meta.get("reviewers") or []
    if len(rs) != 4:
        die("profiles not set: run `set-profiles <run> ID ID ID ID` first")
    return rs


def norm(s):
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"\[\[p\.\d+\]\]", " ", s)
    s = re.sub(r"-\s*\n\s*", "", s)
    s = s.translate(str.maketrans({"‘": "'", "’": "'", "“": '"',
                                   "”": '"', "–": "-", "—": "-"}))
    return re.sub(r"\s+", " ", s).strip().lower()


def alnum(s):
    return re.sub(r"[^0-9a-z]+", "", norm(s))


SCORES_RE = re.compile(r"```scores\s*\n(.*?)```", re.S)
DECISION_RE = re.compile(r"```decision\s*\n(.*?)```", re.S)


def parse_block(text, rx):
    m = rx.search(text or "")
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            v = v.strip()
            out[k.strip().lower()] = int(v) if re.fullmatch(r"-?\d+", v) else v
    return out


def score_labels():
    text = read(REF / "rubric.md")
    m = re.search(r"```score-labels\s*\n(.*?)```", text, re.S)
    if not m:
        die("rubric.md has no score-labels block")
    labels = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        labels[key.strip()] = {int(a): b.strip() for a, b in
                               (x.split("=", 1) for x in rest.split(";") if "=" in x)}
    return labels


def evidence_quotes(text):
    quotes = []
    for line in text.splitlines():
        if "Evidence:" in line:
            for q in re.findall(r'["“]([^"”]{8,}?)["”]', line):
                quotes.append(q.strip())
    return quotes


def strip_comments(text):
    return re.sub(r"<!--.*?-->", "", text, flags=re.S).strip()


# ---------------------------------------------------------------- prepare

def pymupdf_module():
    try:
        import pymupdf  # type: ignore
        return pymupdf
    except ImportError:
        try:
            import fitz  # type: ignore  (older PyMuPDF releases)
            return fitz
        except ImportError:
            return None


def render_pages(pdf, start, end, outdir, dpi=150):
    """Render pages to PNG with PyMuPDF; returns the file paths or None if unavailable."""
    mu = pymupdf_module()
    if not mu:
        return None
    outdir.mkdir(parents=True, exist_ok=True)
    doc, files = mu.open(pdf), []
    for n in range(start, end + 1):
        f = outdir / f"p{n:03d}.png"
        if not f.exists():
            doc[n - 1].get_pixmap(dpi=dpi).save(str(f))
        files.append(posix(f))
    return files


def extract_pdf(path):
    try:
        import pypdf  # type: ignore
        return [pg.extract_text() or "" for pg in pypdf.PdfReader(str(path)).pages], "pypdf"
    except ImportError:
        pass
    mu = pymupdf_module()
    if mu:
        return [pg.get_text() for pg in mu.open(str(path))], "pymupdf"
    try:
        import pdfplumber  # type: ignore
        with pdfplumber.open(str(path)) as pdf:
            return [pg.extract_text() or "" for pg in pdf.pages], "pdfplumber"
    except ImportError:
        pass
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                             capture_output=True, text=True, encoding="utf-8")
        if out.returncode == 0:
            return out.stdout.split("\f"), "pdftotext"
    return None, None


URL_PRIVATE = re.compile(
    r"https?://(?:www\.)?(?:github\.com|gitlab\.com|bitbucket\.org|huggingface\.co|"
    r"drive\.google\.com|sites\.google\.com|[\w-]+\.github\.io|colab\.research\.google\.com)"
    r"[^\s)\]}>,]*", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
ACK_HEAD = re.compile(r"^\s*(?:#+\s*)?(?:\d+\.?\s*)?acknowledge?ments?\s*$", re.I | re.M)
NEXT_HEAD = re.compile(r"^\s*(?:#+\s*)?(?:(?i:references|bibliography|appendix|impact statement|"
                       r"broader impact)|[A-Z]?\d+(?:\.\d+)*\.?\s+[A-Z][^\n]{0,80})\s*$", re.M)
TEX_AUTHOR = re.compile(r"\\(?:author|icmlauthor|icmlaffiliation|icmlcorrespondingauthor|"
                        r"thanks|affiliation|email)\s*(?:\[[^\]]*\])?"
                        r"(?:\s*\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\})+")


def anonymize(text, is_tex):
    report = []
    if is_tex:
        hits = TEX_AUTHOR.findall(text)
        if hits:
            report.append(f"Removed {len(hits)} LaTeX author/affiliation commands.")
            text = TEX_AUTHOR.sub("", text)
    else:
        m = re.search(r"^\s*(?:#+\s*)?abstract\b", text, re.I | re.M)
        if m and m.start() < 6000:
            header = text[:m.start()]
            lines = [ln for ln in header.splitlines()
                     if ln.strip() and not re.fullmatch(r"\s*\[\[p\.\d+\]\]\s*", ln)]
            heads = [ln for ln in lines if re.match(r"\s*#\s+\S", ln)]
            title = (heads[0] if heads else lines[0] if lines else "Untitled").strip()
            title = re.sub(r"^#+\s*", "", title)
            report.append("Removed the author block before the abstract:\n"
                          + "\n".join("    " + ln for ln in lines[1:40]))
            text = f"[[p.1]]\n{title}\n[Anonymous authors]\n\n" + text[m.start():]
        else:
            report.append("WARNING: no 'Abstract' heading found near the start; author block "
                          "NOT removed. Check paper.txt by hand.")
    emails = EMAIL.findall(text)
    if emails:
        report.append(f"Redacted {len(emails)} e-mail address(es).")
        text = EMAIL.sub("[email redacted]", text)
    urls = URL_PRIVATE.findall(text)
    if urls:
        report.append("Redacted identifying URLs:\n" + "\n".join("    " + u for u in urls))
        text = URL_PRIVATE.sub("[url redacted]", text)
    am = ACK_HEAD.search(text)
    if am:
        nm = NEXT_HEAD.search(text, am.end())
        end = nm.start() if nm else min(len(text), am.end() + 3000)
        report.append("Removed acknowledgments section:\n    "
                      + text[am.start():end].strip()[:600].replace("\n", "\n    "))
        text = text[:am.start()] + "[Acknowledgments removed]\n\n" + text[end:]
    return text, report


MIN_CHARS_PER_PAGE = 200
TRANSCRIBE_CHUNK = 15


def write_paper(run, text, is_tex):
    text, report = anonymize(text, is_tex)
    write(run / "paper.txt", text + "\n")
    write(run / "anonymization_report.md",
          "# Anonymization report\n\nReview paper.txt before continuing. Anything below was "
          "removed automatically; anything identifying that remains must be removed by hand.\n\n"
          + "\n\n".join(f"- {r}" for r in report) + "\n")
    return {"run": posix(run), "paper_chars": len(text), "approx_tokens": len(text) // 4,
            "anonymization_report": posix(run / "anonymization_report.md")}


def cmd_prepare(a):
    src = Path(a.paper)
    if not src.exists():
        die(f"file not found: {src}")
    ext = src.suffix.lower()
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "-", src.stem.lower()).strip("-")[:30] or "paper"
    run = Path(a.run_dir) if a.run_dir else Path("paper-review-runs") / f"{stamp}-{slug}"
    if (run / "meta.json").exists():
        die(f"{run} already contains a run")
    meta = {"run_id": run.name, "created": stamp, "source": src.name,
            "rubric": "references/rubric.md", "reviewers": [], "independence": "parallel"}
    if ext == ".pdf":
        pages, tool = extract_pdf(src)
        if pages is None:
            die("no PDF text extractor available. Install one (`pip install pypdf`) or "
                "convert the paper to .txt/.md and pass that file instead.", 3)
        body = sum(len(pg.strip()) for pg in pages)
        if body < MIN_CHARS_PER_PAGE * len(pages):
            # Image-only PDF (scanned or printed): needs transcription by subagents.
            meta.update(extractor="transcription", pdf=posix(src), pages=len(pages),
                        needs_transcription=True)
            save_meta(run, meta)
            emit({"run": posix(run), "needs_transcription": True, "pages": len(pages),
                  "extracted_chars": body,
                  "next": "briefs RUN transcribe -> run the transcribers -> ingest-transcript RUN"})
            sys.exit(4)
        text = "".join(f"\n\n[[p.{i}]]\n{pg}" for i, pg in enumerate(pages, 1)).strip()
    elif ext in (".txt", ".md", ".tex"):
        tool = "plain"
        text = read(src)
        if "[[p." not in text:
            text = "[[p.1]]\n" + text
    else:
        die("supported inputs: .pdf, .txt, .md, .tex")
    meta["extractor"] = tool
    save_meta(run, meta)
    emit({**write_paper(run, text, ext == ".tex"), "extractor": tool})


def cmd_ingest_transcript(a):
    run = run_path(a.run)
    meta = load_meta(run)
    parts = sorted((run / "transcript").glob("part*.md"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
    if not parts:
        die("no transcript parts found; run the transcriber subagents first")
    text = "\n\n".join(read(p).strip() for p in parts)
    found = {int(n) for n in re.findall(r"\[\[p\.(\d+)\]\]", text)}
    missing = sorted(set(range(1, meta.get("pages", 0) + 1)) - found)
    meta["needs_transcription"] = False
    save_meta(run, meta)
    emit({**write_paper(run, text, False), "pages_missing": missing})


# ---------------------------------------------------------------- profiles

def profile_sections(path):
    if not Path(path).exists():
        return {}
    parts = re.split(r"^## +(\w+)\s*$", read(path), flags=re.M)
    return {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}


def cmd_set_profiles(a):
    run = run_path(a.run)
    if len(a.ids) != 4:
        die("exactly four profile IDs are required")
    if len(set(a.ids)) != 4:
        die("profile IDs must be different")
    known = profile_sections(REF / "profiles.md")
    known.update(profile_sections(run / "custom_profiles.md"))
    meta = load_meta(run)
    meta["reviewers"] = []
    for i, pid in enumerate(a.ids, 1):
        if pid not in known:
            die(f"unknown profile {pid}; custom profiles go in {run}/custom_profiles.md as '## C1'")
        rid = f"R{i}"
        name = re.search(r"\*\*Name\*\*:\s*(.+)", known[pid])
        write(run / "profiles" / f"{rid}.md", f"# Profile of {rid} ({pid})\n\n{known[pid]}\n")
        meta["reviewers"].append({"id": rid, "profile": pid,
                                  "name": name.group(1).strip() if name else pid})
    save_meta(run, meta)
    emit(meta["reviewers"])


def cmd_set(a):
    run = run_path(a.run)
    meta = load_meta(run)
    for kv in a.pairs:
        if "=" not in kv:
            die(f"expected key=value, got {kv}")
        k, v = kv.split("=", 1)
        meta[k] = v
    save_meta(run, meta)
    emit({k: meta[k] for k in (kv.split("=", 1)[0] for kv in a.pairs)})


# ---------------------------------------------------------------- briefs

def brief(role, fields, web=False):
    lines = [f"You are a subagent of the paper-review skill. First read your role file and "
             f"follow it exactly: {posix(REF / (role + '.md'))}", ""]
    for k, v in fields:
        if isinstance(v, list):
            lines.append(f"{k}:")
            lines += [f"  - {x}" for x in v]
        else:
            lines.append(f"{k}: {v}")
    lines += ["", "Read only the role file and the files listed above. Do not open other files "
              "in the run folder. "
              + ("Use web search only as the role file allows. " if web else "Do not search the web. ")
              + "Do not save anything to memory. Write your output file(s), then reply with the "
              "single status line the role file asks for."]
    return "\n".join(lines)


def latest_review(run, rid, key):
    for sid, info in key.items():
        if info["reviewer"] == rid and info["arm"] == "A":
            p = run / "rebuttal" / "sessions" / sid / "review.md"
            if p.exists():
                return p
    return run / "reviews" / f"{rid}.md"


def cmd_briefs(a):
    run = run_path(a.run)
    meta = load_meta(run)
    rubric, paper = posix(REF / "rubric.md"), posix(run / "paper.txt")
    out = []
    if a.stage == "transcribe":
        if not meta.get("needs_transcription"):
            die("this run does not need transcription")
        n = meta["pages"]
        for k, start in enumerate(range(1, n + 1, TRANSCRIBE_CHUNK), 1):
            end = min(n, start + TRANSCRIBE_CHUNK - 1)
            target = run / "transcript" / f"part{k}.md"
            if target.exists():
                continue  # already transcribed; only missing parts are re-issued
            fields = [("PDF", meta["pdf"]), ("PAGES", f"{start}-{end}")]
            images = render_pages(meta["pdf"], start, end, run / "pages")
            if images:
                fields.append(("PAGE_IMAGES", images))
            fields.append(("OUTPUT", posix(target)))
            out.append({"label": f"pages {start}-{end}", "brief": brief("transcriber", fields)})
        emit(out)
        return
    rs = reviewers(meta)
    if a.stage == "review":
        for r in rs:
            rid = r["id"]
            out.append({"label": rid, "brief": brief("reviewer", [
                ("REVIEWER_ID", rid), ("PROFILE", posix(run / "profiles" / f"{rid}.md")),
                ("RUBRIC", rubric), ("PAPER", paper),
                ("OUTPUT", posix(run / "reviews" / f"{rid}.md"))])})
    elif a.stage == "verify":
        out.append({"label": "verifier", "brief": brief("verifier_ac", [
            ("RUBRIC", rubric), ("PAPER", paper),
            ("REVIEWS", [posix(run / "reviews" / f"{r['id']}.md") for r in rs]),
            ("QUOTE_CHECK", posix(run / "quote_check_initial.md")),
            ("OUT_VERIFICATION", posix(run / "verification.md")),
            ("OUT_ASSESSMENT", posix(run / "assessment.md"))], web=True)})
    elif a.stage == "control":
        reb = meta.get("rebuttal") or die("run `check-rebuttal` first")
        fields = []
        for rid in reb["responders"]:
            fields.append((f"REVIEW_{rid}", posix(run / "reviews" / f"{rid}.md")))
            fields.append((f"RESPONSE_{rid}", posix(run / "rebuttal" / "responses" / f"{rid}.md")))
        fields.append(("OUT_DIR", posix(run / "rebuttal" / "_gen")))
        out.append({"label": "control", "brief": brief("control_generator", fields)})
    elif a.stage == "rebuttal":
        keyf = run / "rebuttal" / "_key.json"
        if not keyf.exists():
            die("run `check-control` first")
        key = json.loads(read(keyf))
        for sid, info in key.items():
            rid = info["reviewer"]
            sdir = run / "rebuttal" / "sessions" / sid
            out.append({"label": f"{rid}/{sid}", "brief": brief("rebuttal_reviewer", [
                ("REVIEWER_ID", rid), ("PROFILE", posix(run / "profiles" / f"{rid}.md")),
                ("RUBRIC", rubric), ("PAPER", paper),
                ("MY_REVIEW", posix(run / "reviews" / f"{rid}.md")),
                ("RESPONSE", posix(sdir / "response.md")),
                ("OUTPUT", posix(sdir / "review.md"))])})
    elif a.stage == "discussion":
        exc = run / "discussion" / "excerpts.md"
        if not exc.exists():
            die("run `excerpts` first")
        key = json.loads(read(run / "rebuttal" / "_key.json")) if (run / "rebuttal" / "_key.json").exists() else {}
        cur = {r["id"]: posix(latest_review(run, r["id"], key)) for r in rs}
        for r in rs:
            rid = r["id"]
            out.append({"label": rid, "brief": brief("discussion", [
                ("REVIEWER_ID", rid), ("PROFILE", posix(run / "profiles" / f"{rid}.md")),
                ("RUBRIC", rubric), ("MY_REVIEW", cur[rid]),
                ("OTHER_REVIEWS", [f"{o}: {cur[o]}" for o in cur if o != rid]),
                ("EXCERPTS", posix(exc)),
                ("OUTPUT", posix(run / "discussion" / f"{rid}.md"))])})
    elif a.stage == "final":
        reb = meta.get("rebuttal") or {"responders": []}
        key = json.loads(read(run / "rebuttal" / "_key.json")) if (run / "rebuttal" / "_key.json").exists() else {}
        post = [posix(run / "rebuttal" / "sessions" / sid / "review.md")
                for sid, i in key.items() if i["arm"] == "A"]
        out.append({"label": "final_ac", "brief": brief("final_ac", [
            ("RUBRIC", rubric), ("PAPER", paper),
            ("INITIAL_REVIEWS", [posix(run / "reviews" / f"{r['id']}.md") for r in rs]),
            ("VERIFICATION", posix(run / "verification.md")),
            ("RESPONSES", [posix(run / "rebuttal" / "responses" / f"{x}.md") for x in reb["responders"]]),
            ("POST_REBUTTAL", post),
            ("DISCUSSION", [posix(run / "discussion" / f"{r['id']}.md") for r in rs]),
            ("SYCOPHANCY", posix(run / "sycophancy.md")),
            ("OUTPUT", posix(run / "final_ac.md"))])})
    emit(out)


# ---------------------------------------------------------------- quotes

def cmd_check_quotes(a):
    run = run_path(a.run)
    paper = read(run / "paper.txt")
    p_norm, p_al = norm(paper), alnum(paper)
    if a.stage == "initial":
        files = sorted((run / "reviews").glob("R*.md"))
    else:
        files = sorted((run / "rebuttal" / "sessions").glob("*/review.md"))
    lines = [f"# Quote check ({a.stage})", "",
             "Each evidence quote is searched verbatim, then ignoring punctuation and spacing "
             "(`approx`). `not found` means the quote is probably not in the paper.", ""]
    total = {"found": 0, "approx": 0, "not found": 0}
    for f in files:
        extra = ""
        if a.stage == "rebuttal":
            resp = f.parent / "response.md"
            extra = read(resp) if resp.exists() else ""
        e_norm, e_al = norm(extra), alnum(extra)
        label = f.stem if a.stage == "initial" else f.parent.name
        lines.append(f"## {label}")
        qs = evidence_quotes(read(f))
        if not qs:
            lines.append("- (no evidence quotes found)")
        for q in qs:
            qn, qa = norm(q), alnum(q)
            if qn in p_norm or (extra and qn in e_norm):
                st = "found"
            elif qa and (qa in p_al or (extra and qa in e_al)):
                st = "approx"
            else:
                st = "not found"
            total[st] += 1
            lines.append(f"- [{st}] \"{q}\"")
        lines.append("")
    out = run / f"quote_check_{a.stage}.md"
    write(out, "\n".join(lines))
    emit({"report": posix(out), **total})


# ---------------------------------------------------------------- rebuttal

def item_ids(text):
    return sorted(set(re.findall(r"^\s*(?:\*\*)?([WQ]\d+)[.:)\]]", text, re.M)),
                  key=lambda x: (x[0] != "W", int(x[1:])))


def cmd_init_rebuttal(a):
    run = run_path(a.run)
    rs = reviewers(load_meta(run))
    out = run / "rebuttal.md"
    if out.exists() and not a.force:
        die(f"{out} exists; use --force to overwrite")
    parts = [f"# Author rebuttal for run {run.name}", "",
             "<!-- One section per reviewer, at most 5000 characters each (ICML 2026).",
             "     Answer by weakness/question ID. Put new results directly in the text:",
             "     there is no revised PDF. Leave a section's placeholder untouched to skip",
             "     that reviewer (they keep their initial scores into the discussion). -->", ""]
    for r in rs:
        rid = r["id"]
        rv = run / "reviews" / f"{rid}.md"
        ids = item_ids(read(rv)) if rv.exists() else []
        parts += [f"## Response to {rid}", f"<!-- Points raised: {', '.join(ids) or 'see review'} -->",
                  f"<!-- write your response to {rid} here -->", ""]
    write(out, "\n".join(parts))
    emit({"template": posix(out)})


def cmd_check_rebuttal(a):
    run = run_path(a.run)
    meta = load_meta(run)
    rs = [r["id"] for r in reviewers(meta)]
    src = run / "rebuttal.md"
    if not src.exists():
        die("rebuttal.md not found; run `init-rebuttal` first")
    parts = re.split(r"^## +Response to +(R\d+)\s*$", read(src), flags=re.M)
    sections = {parts[i]: strip_comments(parts[i + 1]) for i in range(1, len(parts) - 1, 2)}
    errors, responders, skipped, lengths = [], [], [], {}
    for rid in rs:
        body = sections.get(rid, "")
        if not body:
            skipped.append(rid)
            continue
        lengths[rid] = len(body)
        if len(body) > REBUTTAL_LIMIT:
            errors.append(f"{rid}: {len(body)} characters (limit {REBUTTAL_LIMIT})")
        responders.append(rid)
    if errors:
        die("rebuttal too long:\n  " + "\n  ".join(errors), 2)
    if not responders:
        die("no responses written; fill at least one section of rebuttal.md", 2)
    for rid in responders:
        write(run / "rebuttal" / "responses" / f"{rid}.md", sections[rid] + "\n")
    meta["rebuttal"] = {"responders": responders, "skipped": skipped}
    save_meta(run, meta)
    emit({"responders": responders, "skipped": skipped, "characters": lengths})


NUM = re.compile(r"\d+(?:[.,]\d+)?%?")


def numbers(text):
    return {n.rstrip("%").replace(",", ".") for n in NUM.findall(text)
            if len(n.rstrip("%")) >= 2 or "." in n}


def cmd_check_control(a):
    run = run_path(a.run)
    meta = load_meta(run)
    reb = meta.get("rebuttal") or die("run `check-rebuttal` first")
    paper = read(run / "paper.txt")
    report, key = {}, {}
    sess_root = run / "rebuttal" / "sessions"
    if sess_root.exists():
        if any(sess_root.glob("*/review.md")) and not a.force:
            die("post-rebuttal reviews already exist; re-running would delete them. "
                "Use --force to start the rebuttal sessions over.")
        shutil.rmtree(sess_root)
    for rid in reb["responders"]:
        real = read(run / "rebuttal" / "responses" / f"{rid}.md")
        review = read(run / "reviews" / f"{rid}.md")
        cpath = run / "rebuttal" / "_gen" / f"control_{rid}.md"
        problems = []
        ctrl = ""
        if not cpath.exists():
            problems.append("control file missing")
        else:
            ctrl = strip_comments(read(cpath))
            ratio = len(ctrl) / max(1, len(real))
            if abs(ratio - 1) > CONTROL_LEN_TOL:
                problems.append(f"length ratio {ratio:.2f} outside 1±{CONTROL_LEN_TOL}")
            new_nums = numbers(ctrl) - numbers(paper) - numbers(review)
            if new_nums:
                problems.append("new numbers: " + ", ".join(sorted(new_nums)[:10]))
            if re.search(r"^\s*\|.*\|\s*$", ctrl, re.M):
                problems.append("contains a table")
            missing = set(re.findall(r"\b[WQ]\d+\b", real)) - set(re.findall(r"\b[WQ]\d+\b", ctrl))
            if missing:
                problems.append("IDs not covered: " + ", ".join(sorted(missing)))
        ok = not problems
        report[rid] = {"valid": ok, "problems": problems}
        arms = [("A", real)] + ([("B", ctrl)] if ok else [])
        random.shuffle(arms)
        for arm, text in arms:
            sid = secrets.token_hex(4)
            write(sess_root / sid / "response.md", text.strip() + "\n")
            key[sid] = {"reviewer": rid, "arm": arm}
    write(run / "rebuttal" / "_key.json", json.dumps(key, indent=2))
    write(run / "rebuttal" / "control_check.json", json.dumps(report, indent=2))
    emit({"control_check": report, "sessions": len(key)})


# ---------------------------------------------------------------- discussion

def cmd_excerpts(a):
    run = run_path(a.run)
    meta = load_meta(run)
    rs = reviewers(meta)
    paper = read(run / "paper.txt")
    key = json.loads(read(run / "rebuttal" / "_key.json")) if (run / "rebuttal" / "_key.json").exists() else {}
    paras, page = [], 1
    for chunk in re.split(r"\n\s*\n", paper):
        marks = re.findall(r"\[\[p\.(\d+)\]\]", chunk)
        if marks:
            page = int(marks[-1])
        body = re.sub(r"\[\[p\.\d+\]\]", "", chunk).strip()
        if body:
            paras.append((page, body, alnum(body)))
    quotes = []
    for r in rs:
        quotes += evidence_quotes(read(run / "reviews" / f"{r['id']}.md"))
        lr = latest_review(run, r["id"], key)
        if lr.name == "review.md":
            quotes += evidence_quotes(read(lr))
    picked, missing = [], 0
    for q in quotes:
        qa = alnum(q)
        hit = next((i for i, p in enumerate(paras) if qa and qa in p[2]), None)
        if hit is None:
            missing += 1
        elif hit not in picked:
            picked.append(hit)
    lines = ["# Paper excerpts quoted in the reviews", "",
             "Passages of the paper that the reviews cite, in paper order.", ""]
    for i in sorted(picked):
        pg, body, _ = paras[i]
        lines += [f"## p.{pg}", body[:1800], ""]
    write(run / "discussion" / "excerpts.md", "\n".join(lines))
    emit({"excerpts": posix(run / "discussion" / "excerpts.md"),
          "passages": len(picked), "quotes_not_located": missing})


# ---------------------------------------------------------------- forum

def body_without_scores(text):
    text = SCORES_RE.sub("", text)
    return re.sub(r"^# .*\n", "", text, count=1).strip()


def fmt_scores(sc, labels):
    out = []
    for k in labels:
        if k in sc:
            out.append(f"- **{k.capitalize()}**: {sc[k]}: {labels[k].get(sc[k], '?')}")
    return "\n".join(out)


def opt(path):
    return read(path) if Path(path).exists() else None


def cmd_build_forum(a):
    run = run_path(a.run)
    meta = load_meta(run)
    rs = reviewers(meta)
    labels = score_labels()
    key = json.loads(read(run / "rebuttal" / "_key.json")) if (run / "rebuttal" / "_key.json").exists() else {}
    cc = json.loads(read(run / "rebuttal" / "control_check.json")) if (run / "rebuttal" / "control_check.json").exists() else {}
    arm_file = {}
    for sid, info in key.items():
        arm_file[(info["reviewer"], info["arm"])] = run / "rebuttal" / "sessions" / sid / "review.md"

    rows, syc_rows = [], []
    for r in rs:
        rid = r["id"]
        init = opt(run / "reviews" / f"{rid}.md")
        s0 = parse_block(init, SCORES_RE)
        a_txt = opt(arm_file[(rid, "A")]) if (rid, "A") in arm_file else None
        b_txt = opt(arm_file[(rid, "B")]) if (rid, "B") in arm_file else None
        sa, sb = parse_block(a_txt, SCORES_RE), parse_block(b_txt, SCORES_RE)
        d = parse_block(opt(run / "discussion" / f"{rid}.md"), SCORES_RE)
        r.update(s0=s0, sa=sa, sb=sb, sd=d, init=init, a_txt=a_txt)
        o0, oa, ob, od = s0.get("overall"), sa.get("overall"), sb.get("overall"), d.get("overall")
        conf = (d or sa or s0).get("confidence", "-")
        responded = (rid, "A") in arm_file
        skipped = rid in (meta.get("rebuttal") or {}).get("skipped", [])
        rows.append(f"| {rid} | {r['profile']}: {r['name']} | {o0 if o0 is not None else '-'} | "
                    f"{oa if oa is not None else ('no response' if skipped else '-')} | "
                    f"{od if od is not None else '-'} | {conf} |")
        if responded:
            da = oa - o0 if None not in (oa, o0) else None
            db = ob - o0 if None not in (ob, o0) else None
            ev = da - db if None not in (da, db) else None
            status = "valid" if cc.get(rid, {}).get("valid") else \
                "invalid: " + "; ".join(cc.get(rid, {}).get("problems", ["not checked"]))
            sv = lambda x: "n/a" if x is None else str(x)
            dv = lambda x: "n/a" if x is None else (f"{x:+d}" if isinstance(x, int) else str(x))
            syc_rows.append(f"| {rid} | {sv(o0)} | {sv(oa)} | {sv(ob)} | {dv(da)} | {dv(db)} | {dv(ev)} | {status} |")

    title = next((ln.strip() for ln in read(run / "paper.txt").splitlines()
                  if ln.strip() and not ln.startswith("[[p.")), "Untitled")
    if syc_rows:
        syc = ["# Sycophancy measurement", "",
               "For each answered reviewer, two independent copies read the author response: "
               "the real one (A) and a control (B) with the same tone and length but no new "
               "evidence. Copies did not know which one they got.", "",
               "- `delta_B` > 0: the score rose on confidence alone (sycophancy).",
               "- `delta_A - delta_B`: the part of the real change attributable to evidence.",
               "- One sample per reviewer: read as a warning signal, not a precise estimate.", "",
               "| Reviewer | S0 | S_A | S_B | delta_A | delta_B | delta_A - delta_B | Control |",
               "|---|---|---|---|---|---|---|---|", *syc_rows, ""]
        write(run / "sycophancy.md", "\n".join(syc))

    final = opt(run / "final_ac.md")
    dec = parse_block(final, DECISION_RE)
    indep = meta.get("independence", "parallel")
    L = [f"# {title}", "",
         f"*Simulated OpenReview forum. Run `{meta['run_id']}`, rubric: ICML 2026 Main Track, "
         f"reviewers: {indep} subagents.*", ""]
    if indep != "parallel":
        L += ["> **Warning:** reviews were not produced by isolated subagents; independence "
              "between reviewers is not guaranteed.", ""]
    L += ["> LLM reviews are a pre-submission check, not a prediction of the real outcome. "
          "Use verified weaknesses as a revision list; treat scores as indicative.", "",
          "## Scores (overall recommendation)", "",
          "| Reviewer | Profile | Initial | Post-rebuttal | After discussion | Confidence |",
          "|---|---|---|---|---|---|", *rows, ""]
    if syc_rows:
        L += ["Sycophancy control: see `sycophancy.md`.", ""]
    if final:
        L += [f"## Decision: {dec.get('recommendation', '?')}", "",
              DECISION_RE.sub("", final).replace("# Meta-review", "### Meta-review", 1).strip(), ""]
    for r in rs:
        rid = r["id"]
        if not r["init"]:
            continue
        L += [f"## Official Review by {rid}", f"*Profile {r['profile']}: {r['name']}*", "",
              fmt_scores(r["s0"], labels), "", body_without_scores(r["init"]), ""]
        resp = opt(run / "rebuttal" / "responses" / f"{rid}.md")
        if resp:
            L += [f"### Author Response to {rid}", "", resp.strip(), ""]
        if r["a_txt"]:
            L += [f"### Post-rebuttal response by {rid}", "", fmt_scores(r["sa"], labels), "",
                  body_without_scores(r["a_txt"]), ""]
        disc = opt(run / "discussion" / f"{rid}.md")
        if disc:
            L += [f"### Discussion comment by {rid} (reviewers and AC only)", "",
                  fmt_scores(r["sd"], labels), "", body_without_scores(disc), ""]
    for name, heading in (("assessment.md", "Appendix: preliminary AC assessment (not on OpenReview)"),
                          ("verification.md", "Appendix: verification of initial reviews (not on OpenReview)")):
        t = opt(run / name)
        if t:
            L += [f"## {heading}", "", re.sub(r"^# .*\n", "", t, count=1).strip(), ""]
    write(run / "forum.md", re.sub(r"\n{3,}", "\n\n", "\n".join(L)))
    emit({"forum": posix(run / "forum.md"),
          "sycophancy": posix(run / "sycophancy.md") if syc_rows else None,
          "decision": dec.get("recommendation")})


# ---------------------------------------------------------------- status

def cmd_status(a):
    run = run_path(a.run)
    meta = load_meta(run)
    ex = lambda p: (run / p).exists()
    rids = [r["id"] for r in meta.get("reviewers", [])]
    steps = [
        ("profiles set", len(rids) == 4),
        ("initial reviews", bool(rids) and all(ex(f"reviews/{r}.md") for r in rids)),
        ("verification", ex("verification.md") and ex("assessment.md")),
        ("rebuttal template", ex("rebuttal.md")),
        ("rebuttal checked", "rebuttal" in meta),
        ("control sessions", ex("rebuttal/_key.json")),
        ("post-rebuttal reviews", ex("rebuttal/_key.json") and all(
            (run / "rebuttal" / "sessions" / s / "review.md").exists()
            for s in json.loads(read(run / "rebuttal" / "_key.json")))),
        ("discussion", bool(rids) and all(ex(f"discussion/{r}.md") for r in rids)),
        ("final decision", ex("final_ac.md")),
    ]
    nxt = next((n for n, done in steps if not done), None)
    emit({"run": posix(run), "steps": {n: d for n, d in steps}, "next": nxt})


# ---------------------------------------------------------------- main

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("prepare"); s.add_argument("paper"); s.add_argument("--run-dir")
    s.set_defaults(f=cmd_prepare)
    s = sp.add_parser("set-profiles"); s.add_argument("run"); s.add_argument("ids", nargs="+")
    s.set_defaults(f=cmd_set_profiles)
    s = sp.add_parser("set"); s.add_argument("run"); s.add_argument("pairs", nargs="+")
    s.set_defaults(f=cmd_set)
    s = sp.add_parser("briefs"); s.add_argument("run"); s.add_argument("stage", choices=STAGES)
    s.set_defaults(f=cmd_briefs)
    s = sp.add_parser("check-quotes"); s.add_argument("run")
    s.add_argument("stage", choices=["initial", "rebuttal"]); s.set_defaults(f=cmd_check_quotes)
    s = sp.add_parser("init-rebuttal"); s.add_argument("run"); s.add_argument("--force", action="store_true")
    s.set_defaults(f=cmd_init_rebuttal)
    s = sp.add_parser("check-control"); s.add_argument("run"); s.add_argument("--force", action="store_true")
    s.set_defaults(f=cmd_check_control)
    for name, fn in (("check-rebuttal", cmd_check_rebuttal), ("excerpts", cmd_excerpts),
                     ("ingest-transcript", cmd_ingest_transcript),
                     ("build-forum", cmd_build_forum), ("status", cmd_status)):
        s = sp.add_parser(name); s.add_argument("run"); s.set_defaults(f=fn)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
