"""Template answers for the simulated provider.

This is NOT a language model. It recognises common prompt shapes (facts,
arithmetic, rewrites, small code tasks, explanations, multi-part analysis) and
fills templates. Each answer has three layers:

    core   - what every tier returns (sim-small stops here)
    detail - added by sim-mid and sim-large
    extra  - added by sim-large only

so bigger simulated tiers give longer, more complete answers, the way real
model tiers tend to.
"""

from __future__ import annotations

import ast
import operator
import re
from collections.abc import Callable
from dataclasses import dataclass

TIER_MODEL = {"simple": "sim-small", "medium": "sim-mid", "complex": "sim-large"}


@dataclass
class Layers:
    kind: str
    core: str
    detail: str = ""
    extra: str = ""


def label_line(model: str) -> str:
    return f"[Simulated answer from {model}. Template text, not a real model.]"


# --------------------------------------------------------------------- facts

FACTS: list[tuple[str, str]] = [
    (r"capital of france", "The capital of France is Paris."),
    (r"capital of canada", "The capital of Canada is Ottawa."),
    (r"capital of italy", "The capital of Italy is Rome."),
    (r"capital of japan", "The capital of Japan is Tokyo."),
    (r"capital of australia", "The capital of Australia is Canberra, not Sydney."),
    (r"hours (are )?in a week", "There are 168 hours in a week (7 days x 24 hours)."),
    (r"days (are )?in a week", "There are 7 days in a week."),
    (r"days .*leap year", "A leap year has 366 days."),
    (r"invented the telephone", "Alexander Graham Bell is credited with inventing the telephone; he patented it in 1876."),
    (r"\bnasa\b", "NASA stands for National Aeronautics and Space Administration."),
    (r"antonym .*generous", "A common antonym of \"generous\" is \"stingy\"."),
    (r"largest desert", "The largest desert is Antarctica, a polar desert. The largest hot desert is the Sahara."),
    (r"bytes .*kilobyte", "A kilobyte is 1,000 bytes in SI units. 1,024 bytes is a kibibyte (KiB), which older software also calls a kilobyte."),
    (r"symbol o\b", "Oxygen has the chemical symbol O."),
    (r"symbol for gold", "The chemical symbol for gold is Au."),
    (r"symbol for iron", "The chemical symbol for iron is Fe."),
    (r"wrote hamlet", "William Shakespeare wrote Hamlet, around 1600."),
    (r"wrote the odyssey", "The Odyssey is attributed to the ancient Greek poet Homer."),
    (r"pride and prejudice", "Jane Austen wrote Pride and Prejudice, published in 1813."),
    (r"author of 1984|wrote 1984", "George Orwell wrote 1984, published in 1949."),
    (r"plural of .?cactus", "The standard plural is \"cacti\"; \"cactuses\" is also accepted."),
    (r"plural of .?mouse", "The plural of \"mouse\" is \"mice\" (for computer mice, \"mouses\" is also seen)."),
    (r"\bdna\b.*stand", "DNA stands for deoxyribonucleic acid."),
    (r"\bhttp\b.*stand", "HTTP stands for HyperText Transfer Protocol."),
    (r"\bcpu\b.*stand", "CPU stands for Central Processing Unit."),
    (r"centimeters .*meter", "There are 100 centimeters in a meter."),
    (r"closest to the sun", "Mercury is the planet closest to the Sun."),
    (r"smallest prime", "The smallest prime number is 2. It is also the only even prime."),
    (r"starry night", "Vincent van Gogh painted The Starry Night in 1889."),
    (r"mona lisa", "Leonardo da Vinci painted the Mona Lisa."),
    (r"opposite of .?cold", "The opposite of \"cold\" is \"hot\" (or \"warm\")."),
    (r"soccer team", "Each soccer team has 11 players on the field, including the goalkeeper."),
    (r"plants absorb", "Plants absorb carbon dioxide (CO2) from the air and use it in photosynthesis."),
    (r"largest planet", "Jupiter is the largest planet in the solar system."),
    (r"red planet", "Mars is known as the Red Planet."),
    (r"boiling point of water in fahrenheit", "Water boils at 212 degrees Fahrenheit at sea level."),
    (r"freezing point of water in celsius", "Water freezes at 0 degrees Celsius at standard pressure."),
    (r"walk on the moon", "Neil Armstrong was the first person to walk on the Moon, on 20 July 1969."),
    (r"berlin wall", "The Berlin Wall fell in 1989, on 9 November."),
    (r"largest ocean|ocean is the largest", "The Pacific is the largest ocean."),
    (r"legs does a spider", "A spider has 8 legs."),
    (r"how many continents", "There are 7 continents by the most common convention."),
    (r"speed of light", "The speed of light in a vacuum is about 300,000 km per second (299,792 km/s)."),
    (r"currency .*japan", "Japan uses the Japanese yen (JPY)."),
    (r"penicillin", "Alexander Fleming discovered penicillin in 1928."),
    (r"hexagon", "A hexagon has 6 sides."),
    (r"blue and yellow", "Mixing blue and yellow gives green."),
    (r"language .*brazil", "The official language of Brazil is Portuguese."),
    (r"primary colors", "The traditional primary colors are red, yellow and blue (red, green and blue for light)."),
    (r"tallest mountain", "Mount Everest is the tallest mountain above sea level, at about 8,849 m."),
    (r"ounces .*pound", "There are 16 ounces in a pound."),
    (r"time zone .*tokyo", "Tokyo uses Japan Standard Time (JST), UTC+9."),
    (r"christmas day", "Christmas Day is on 25 December."),
    (r"guacamole", "The main ingredient in guacamole is avocado."),
    (r"tomato", "Botanically a tomato is a fruit; in cooking it is usually treated as a vegetable."),
    (r"extension .*python", "Python scripts use the .py file extension."),
    (r"\brsvp\b", "RSVP comes from the French \"repondez s'il vous plait\", meaning \"please reply\"."),
]

TRANSLATIONS: list[tuple[str, str, str]] = [
    ("good morning", "spanish", "\"Good morning\" in Spanish is \"Buenos dias\" (written \"Buenos días\")."),
    ("thank you", "italian", "\"Thank you\" in Italian is \"Grazie\"."),
    ("cat", "french", "\"Cat\" in French is \"chat\" (le chat)."),
    ("hello", "french", "\"Hello\" in French is \"Bonjour\"."),
    ("thank you", "spanish", "\"Thank you\" in Spanish is \"Gracias\"."),
    ("reservation", "german", "Wir freuen uns, Ihre Reservierung fuer zwei Naechte zu bestaetigen."),
]

# --------------------------------------------------------------- glossary

GLOSSARY: list[tuple[str, str, str, str]] = [
    (r"load balancer",
     "A load balancer spreads incoming requests across several servers so no single server is overloaded.",
     "It also runs health checks and stops sending traffic to servers that fail them, which improves availability.",
     "Common strategies are round robin, least connections and hashing on the client IP; layer 4 balancers route by connection, layer 7 balancers can route by URL or header."),
    (r"recursion",
     "Recursion is when a function solves a problem by calling itself on a smaller version of the same problem, until it reaches a base case.",
     "Example: factorial(n) = n * factorial(n - 1), with factorial(0) = 1 as the base case.",
     "Each call uses stack space, so very deep recursion can overflow the stack; an iterative loop or memoization is often safer for large inputs."),
    (r"\bram\b.*storage|storage.*\bram\b",
     "RAM is fast, temporary memory the computer uses for work in progress; storage (SSD or hard drive) keeps files permanently.",
     "RAM is cleared when the power goes off, while storage keeps data. RAM is much faster but smaller and more expensive per gigabyte.",
     "More RAM helps you run more programs at once; more storage lets you keep more files."),
    (r"\bget\b.*\bpost\b",
     "GET requests fetch data and should not change anything on the server; POST requests send data to create or change something.",
     "GET parameters go in the URL and can be cached or bookmarked; POST data goes in the request body.",
     "GET is idempotent and safe to retry; POST generally is not, so clients should be careful about retrying it."),
    (r"\bvpn\b",
     "A VPN creates an encrypted tunnel between your device and a VPN server, so people on your local network cannot read your traffic.",
     "Websites see the VPN server's address instead of yours, which hides your location from them.",
     "A VPN does not make you anonymous: the VPN provider can see your traffic, so trust in the provider matters."),
    (r"\bindex\b.*database|database.*\bindex\b",
     "A database index is a sorted lookup structure (usually a B-tree) that lets the database find rows without scanning the whole table.",
     "It works like a book index: jump straight to the matching entries instead of reading every page.",
     "Indexes speed up reads but slow down writes and use extra storage, so index the columns you filter and join on most."),
    (r"version control",
     "Version control records every change to a set of files, so you can see who changed what, when, and go back to earlier versions.",
     "Teams use it (usually Git) to work in parallel on branches and merge their changes safely.",
     "It also enables code review, automated testing on every change and a reliable history for debugging."),
    (r"binary search",
     "Binary search finds an item in a sorted list by checking the middle element and discarding the half that cannot contain the target.",
     "Each step halves the search range, so it takes about log2(n) steps: around 20 for a million items.",
     "It only works on sorted data, and off-by-one errors in the low/high bounds are the most common bug."),
    (r"weather.*climate|climate.*weather",
     "Weather is the short-term state of the atmosphere (today's rain or heat); climate is the average pattern of weather over decades.",
     "Put simply: weather is what you get on a given day, climate is what you expect over the years.",
     "That is why one cold winter does not disprove a warming climate trend."),
    (r"virus.*bacteri|bacteri.*virus",
     "Bacteria are living single-celled organisms that can reproduce on their own; viruses are much smaller and can only reproduce inside a host cell.",
     "Antibiotics can treat many bacterial infections but do not work on viruses.",
     "Many bacteria are harmless or useful, for example in digestion, while viruses always depend on a host."),
    (r"stocks.*bonds|bonds.*stocks",
     "A stock is a share of ownership in a company; a bond is a loan to a company or government that pays interest.",
     "Stocks usually offer higher long-term returns with more volatility; bonds pay more predictable income with lower risk.",
     "Many portfolios mix both, shifting toward bonds as the time horizon gets shorter."),
    (r"greenhouse effect",
     "The greenhouse effect is how gases such as carbon dioxide and methane trap heat in the atmosphere, keeping Earth warmer than it would otherwise be.",
     "Sunlight warms the surface, the surface gives off heat, and greenhouse gases absorb and re-emit part of it back down.",
     "Burning fossil fuels adds more of these gases, which strengthens the effect and raises average temperatures."),
    (r"solar panel",
     "Solar panels turn sunlight into electricity using photovoltaic cells, usually made of silicon.",
     "Light knocks electrons loose in the silicon, and the cell's structure pushes them into a direct current.",
     "An inverter converts that direct current into the alternating current used by homes and the grid."),
    (r"credit score",
     "A credit score is a number that estimates how likely you are to repay borrowed money, based on your credit history.",
     "The main factors are payment history, how much of your available credit you use, length of history, new applications and the mix of credit types.",
     "Paying on time and keeping balances low relative to limits have the largest effect."),
    (r"water cycle",
     "Water evaporates from oceans, lakes and plants into the air as vapor.",
     "The vapor cools and condenses into clouds, then falls as rain or snow.",
     "It collects in rivers, lakes, oceans and groundwater, and the cycle starts again."),
    (r"hash table",
     "A hash table stores key-value pairs and uses a hash function to turn each key into an array index, giving average O(1) lookups.",
     "When two keys land on the same index (a collision), the table stores both, for example in a small list, or probes for another slot.",
     "It resizes when it gets too full to keep operations fast."),
    (r"rest api",
     "A REST API exposes resources over HTTP using standard methods: GET to read, POST to create, PUT or PATCH to update and DELETE to remove.",
     "Example endpoint: GET /users/42 returns the user with id 42 as JSON.",
     "REST APIs are stateless: each request carries everything the server needs, which makes them easy to scale and cache."),
    (r"docker",
     "Docker packages an application and its dependencies into a container that runs the same way on any machine with Docker installed.",
     "Containers share the host's kernel, so they start faster and use less memory than virtual machines.",
     "They are used for consistent development environments, CI pipelines and deploying services."),
    (r"\btcp\b.*\budp\b",
     "TCP is connection-based and guarantees ordered, reliable delivery; UDP sends packets without guarantees, which makes it faster and lighter.",
     "TCP suits web pages, email and file transfers; UDP suits live video, voice and games where speed matters more than every packet.",
     "TCP retransmits lost packets and controls congestion; with UDP the application has to handle loss itself if it cares."),
    (r"photosynthesis",
     "Photosynthesis is how plants make their own food: they use sunlight to turn water and carbon dioxide into sugar, and release oxygen.",
     "It happens in the green parts of the leaf, where chlorophyll captures the light.",
     "That released oxygen is what animals, including us, breathe."),
    (r"compound interest",
     "Compound interest means you earn interest on your interest, not just on the original amount.",
     "Example: $1,000 at 5% a year becomes $1,050 after one year and $1,102.50 after two, because year two's interest is paid on $1,050.",
     "Formula: A = P(1 + r/n)^(nt). The longer the time, the bigger the effect."),
]

LISTS: list[tuple[str, list[str]]] = [
    (r"clearer emails|writing clear", [
        "Put the main point or request in the first two sentences.",
        "Use a specific subject line that says what the email is about.",
        "Keep paragraphs short and use a list for several items.",
        "End with a clear next step and a deadline if there is one.",
        "Reread once and cut words that do not add anything.",
    ]),
    (r"questions to ask .*interview", [
        "What does success look like in this role after six months?",
        "What are the biggest challenges the team is facing right now?",
        "How does the team give and receive feedback?",
        "What do you enjoy most about working here?",
        "What are the next steps in the hiring process?",
    ]),
    (r"electric cars", [
        "Lower running costs, since electricity usually costs less per mile than gasoline.",
        "Less maintenance: no oil changes and fewer moving parts.",
        "No tailpipe emissions, which improves local air quality.",
        "Quiet, smooth acceleration.",
    ]),
    (r"team-building|team building", [
        "A weekly 20-minute online quiz with rotating hosts.",
        "A shared playlist where everyone adds a song and explains the choice.",
        "Virtual coffee pairings that match random colleagues each week.",
        "A remote escape-room game.",
        "Show-and-tell sessions about a hobby or workspace.",
    ]),
    (r"job interview|interview checklist|preparing for .*interview", [
        "Research the company, its products and recent news.",
        "Reread the job description and match your experience to each requirement.",
        "Prepare three short stories that show results you achieved.",
        "Prepare questions to ask the interviewer.",
        "Check the time, location or video link, and test your setup.",
    ]),
]

NUMBER_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "ten": 10}

# -------------------------------------------------------------- arithmetic

# Binary operators take two arguments and unary operators one, so the callables are typed
# loosely; _safe_eval only ever calls them with the arity matching the AST node.
_OPS: dict[type[ast.AST], Callable[..., float]] = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg,
}


def _safe_eval(expr: str) -> float | None:
    """Evaluate +, -, *, /, ** over numbers only. Returns None for anything else."""
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return None

    def ev(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            if isinstance(node.op, ast.Pow) and abs(ev(node.right)) > 12:
                raise ValueError("exponent too large")
            return _OPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        raise ValueError("unsupported")

    try:
        return float(ev(tree))
    except (ValueError, ZeroDivisionError, OverflowError):
        return None


def _fmt(n: float) -> str:
    if abs(n - round(n)) < 1e-9:
        return f"{round(n):,}"
    return f"{n:,.4f}".rstrip("0").rstrip(".")


def _arithmetic(prompt: str) -> str | None:
    lower = prompt.lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)", lower)
    if m:
        pct, base = float(m.group(1)), float(m.group(2))
        return f"{_fmt(pct)}% of {_fmt(base)} is {_fmt(pct / 100 * base)}."
    m = re.search(r"square root of (\d+(?:\.\d+)?)", lower)
    if m:
        value = float(m.group(1))
        return f"The square root of {_fmt(value)} is {_fmt(value ** 0.5)}."
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*degrees fahrenheit to celsius", lower)
    if m:
        f = float(m.group(1))
        return f"{_fmt(f)} degrees Fahrenheit is about {(f - 32) * 5 / 9:.1f} degrees Celsius, using C = (F - 32) x 5/9."
    m = re.search(r"(\d+(?:\.\d+)?)\s*kilometers? to miles", lower)
    if m:
        km = float(m.group(1))
        return f"{_fmt(km)} kilometers is about {km * 0.621371:.2f} miles."
    m = re.search(r"minutes .*in (\w+) hours", lower)
    if m:
        hours = NUMBER_WORDS.get(m.group(1)) or (int(m.group(1)) if m.group(1).isdigit() else None)
        if hours:
            return f"There are {hours * 60} minutes in {hours} hours."
    m = re.search(r"round (\d+\.\d+) to (\w+) decimal", lower)
    if m:
        places = NUMBER_WORDS.get(m.group(2)) or (int(m.group(2)) if m.group(2).isdigit() else 2)
        return f"{m.group(1)} rounded to {places} decimal places is {round(float(m.group(1)), places)}."
    expr = lower
    for word, sym in (("multiplied by", "*"), ("times", "*"), ("plus", "+"), ("minus", "-"), ("divided by", "/")):
        expr = expr.replace(word, sym)
    expr = re.sub(r"(?<=\d)\s*x\s*(?=\d)", "*", expr).replace("^", "**")
    candidates = re.findall(r"[\d\.\s\+\-\*/\(\)]{3,}", expr)
    for cand in sorted(candidates, key=len, reverse=True):
        cand = cand.strip()
        if re.search(r"\d\s*(\*\*|[\+\-\*/])\s*\(?\d", cand):
            evaluated = _safe_eval(cand)
            if evaluated is not None:
                shown = cand.replace("**", "^").replace("*", "x")
                return f"{shown} = {_fmt(evaluated)}."
    return None


# ------------------------------------------------------------------ helpers

def _quoted(prompt: str) -> str | None:
    m = re.search(r"[\"\u201c]([^\"\u201d]{2,})[\"\u201d]", prompt)
    return m.group(1).strip() if m else None


def _after_colon(prompt: str) -> str | None:
    if ":" not in prompt:
        return None
    tail = prompt.split(":", 1)[1].strip()
    return tail or None


def _topic(prompt: str) -> str:
    text = prompt.strip().rstrip("?.!")
    text = re.sub(
        r"^(please\s+)?(can you\s+)?(explain|describe|summarize|tell me about|what is|what are|what's|how does|how do|give me|write|create|draft|design)\s+",
        "", text, flags=re.I,
    )
    text = re.sub(r"^(the|a|an|what|how)\s+", "", text, flags=re.I)
    text = re.sub(r"\s+(in simple terms|in plain language|in general terms|with (a small |an )?example|for a \d+-year-old).*$", "", text, flags=re.I)
    return text[:120] or "this topic"


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


def _end(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


# -------------------------------------------------------------- rewrites

_SLANG = [
    (r"\bhey\b", "Hello"), (r"\bhi\b", "Hello"), (r"\bu\b", "you"), (r"\bur\b", "your"),
    (r"\basap\b", "as soon as possible"), (r"\bpls\b|\bplz\b", "please"), (r"\bthx\b", "thank you"),
    (r"\bcan you\b", "could you"), (r"\bwanna\b", "want to"), (r"\bgonna\b", "going to"),
]
_LEGAL = [
    (r"pursuant to the aforementioned agreement", "under the agreement"),
    (r"the party of the first part", "the first party"),
    (r"shall remit payment forthwith", "must pay right away"),
    (r"\bhereinafter\b", "from now on"), (r"\bprior to\b", "before"), (r"\bin the event that\b", "if"),
]
_FILLER = [
    r"in my personal opinion,?\s*", r"i think that\s*", r"i think\s*", r"\bprobably\s*", r"\bat some point\s*",
    r"\breally\s*", r"\bbasically\s*", r"\bactually\s*", r"\bjust\s*", r"\bvery\s*",
]


def _rewrite(prompt: str) -> Layers | None:
    lower = prompt.lower()
    if not re.search(r"\b(rewrite|rephrase|reword|make this|turn this|convert this text)\b", lower):
        return None
    source = _quoted(prompt) or _after_colon(prompt) or ""
    if not source:
        return Layers("rewrite", "Please include the text you want rewritten, for example in quotes.")
    if "bullet" in lower or "list" in lower:
        items = [i.strip(" .") for i in re.split(r",|\band also\b|\band\b", source) if i.strip(" .")]
        body = "\n".join(f"- {_cap(i)}" for i in items)
        return Layers("rewrite", body, "Each item is now on its own line so it is easy to scan.",
                      "Tasks (like calling the plumber) could go in a separate list from groceries.")
    text = source
    if "plain english" in lower or "simple" in lower:
        for pat, rep in _LEGAL:
            text = re.sub(pat, rep, text, flags=re.I)
        why = "Legal phrasing is replaced with everyday words; the meaning stays the same."
    elif "concise" in lower or "shorter" in lower:
        for pat in _FILLER:
            text = re.sub(pat, "", text, flags=re.I)
        text = re.sub(r"\bconsider (\w+?)ing\b", r"\1", text, flags=re.I)
        text = re.sub(r"\s{2,}", " ", text).strip()
        why = "Filler phrases (\"in my personal opinion\", \"I think\", \"probably\") are removed."
    elif "friend" in lower or "warm" in lower:
        if re.search(r"denied|rejected|declined", text, re.I):
            text = ("Thanks for your request. Unfortunately we can't approve it this time, "
                    "but we'd be happy to help you find another option.")
        else:
            text = f"Thanks so much! {_end(_cap(text))} Let us know if there's anything else we can do."
        why = "The message thanks the reader, softens the refusal and offers a next step."
    else:
        for pat, rep in _SLANG:
            text = re.sub(pat, rep, text, flags=re.I)
        why = "Casual abbreviations are spelled out and the request is phrased politely."
    text = _end(_cap(text.strip()))
    return Layers("rewrite", f"\"{text}\"", why,
                  "If you share who will read it, the tone can be tuned further.")


# ------------------------------------------------------------------ code

_PY = {
    "palindrome": ("def is_palindrome(text: str) -> bool:\n"
                   "    cleaned = \"\".join(ch.lower() for ch in text if ch.isalnum())\n"
                   "    return cleaned == cleaned[::-1]"),
    "factorial": ("def factorial(n: int) -> int:\n"
                  "    if n < 0:\n        raise ValueError(\"n must be non-negative\")\n"
                  "    result = 1\n    for i in range(2, n + 1):\n        result *= i\n    return result"),
    "largest": ("def largest(numbers: list[float]) -> float:\n"
                "    if not numbers:\n        raise ValueError(\"list is empty\")\n"
                "    best = numbers[0]\n    for n in numbers[1:]:\n        if n > best:\n            best = n\n    return best"),
    "duplicates": ("def remove_duplicates(items: list) -> list:\n"
                   "    seen = set()\n    return [x for x in items if not (x in seen or seen.add(x))]"),
    "capitalize": ("def capitalize_words(text: str) -> str:\n"
                   "    return \" \".join(word[:1].upper() + word[1:] for word in text.split(\" \"))"),
    "count words": ("def count_words(path: str) -> int:\n"
                    "    with open(path, encoding=\"utf-8\") as fh:\n        return sum(len(line.split()) for line in fh)"),
    "reverse": ("def reverse_string(text: str) -> str:\n    return text[::-1]"),
    "binary search": ("def binary_search(items: list[int], target: int) -> int:\n"
                      "    lo, hi = 0, len(items) - 1\n    while lo <= hi:\n        mid = (lo + hi) // 2\n"
                      "        if items[mid] == target:\n            return mid\n"
                      "        if items[mid] < target:\n            lo = mid + 1\n        else:\n            hi = mid - 1\n    return -1"),
    "fibonacci": ("def fibonacci(n: int) -> list[int]:\n"
                  "    seq = [0, 1]\n    while len(seq) < n:\n        seq.append(seq[-1] + seq[-2])\n    return seq[:n]"),
    "adds two numbers": ("def add(a, b):\n    return a + b\n\n\ndef test_add():\n"
                         "    assert add(2, 3) == 5\n    assert add(-1, 1) == 0\n    assert add(0.1, 0.2) == pytest.approx(0.3)"),
}
_JS = {
    "palindrome": ("function isPalindrome(text) {\n"
                   "  const cleaned = text.toLowerCase().replace(/[^a-z0-9]/g, \"\");\n"
                   "  return cleaned === [...cleaned].reverse().join(\"\");\n}"),
    "duplicates": "function removeDuplicates(items) {\n  return [...new Set(items)];\n}",
    "capitalize": ("function capitalizeWords(text) {\n"
                   "  return text.split(\" \").map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(\" \");\n}"),
    "debounce": ("function debounce(fn, waitMs) {\n  let timer;\n  return function (...args) {\n"
                 "    clearTimeout(timer);\n    timer = setTimeout(() => fn.apply(this, args), waitMs);\n  };\n}"),
    "factorial": ("function factorial(n) {\n  if (n < 0) throw new RangeError(\"n must be non-negative\");\n"
                  "  let result = 1;\n  for (let i = 2; i <= n; i++) result *= i;\n  return result;\n}"),
    "largest": "function largest(numbers) {\n  if (!numbers.length) throw new Error(\"empty array\");\n  return Math.max(...numbers);\n}",
    "arrow": "function add(a, b) {\n  return a + b;\n}",
}
_SQL = [
    (r"count users .*(last|past) (7|seven) days|signed up in the last",
     "SELECT COUNT(*) AS new_users\nFROM users\nWHERE created_at >= CURRENT_DATE - INTERVAL '7 days';"),
    (r"average salary per department",
     "SELECT department, AVG(salary) AS avg_salary\nFROM employees\nGROUP BY department\nORDER BY avg_salary DESC;"),
    (r"recent orders",
     "SELECT *\nFROM orders\nORDER BY created_at DESC\nLIMIT 10;"),
]
_REGEX = [
    (r"email", r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$",
     "It matches a local part, an @, a domain and a top-level domain of two or more letters.",
     "Full RFC 5322 validation is much more complex; for sign-ups, sending a confirmation email is the reliable check."),
    (r"zip", r"^\d{5}(-\d{4})?$",
     "It matches five digits, optionally followed by a hyphen and four more (ZIP+4).",
     "Anchor it with ^ and $ so longer strings like 123456 do not match."),
]
_CODE_KEYS = [
    ("palindrome", "palindrome"), ("factorial", "factorial"), ("largest", "largest"), ("max", "largest"),
    ("duplicate", "duplicates"), ("capitaliz", "capitalize"), ("count the words", "count words"),
    ("count words", "count words"), ("revers", "reverse"), ("binary search", "binary search"),
    ("fibonacci", "fibonacci"), ("debounce", "debounce"), ("arrow function", "arrow"),
    ("adds two numbers", "adds two numbers"),
]


def _code(prompt: str) -> Layers | None:
    lower = prompt.lower()
    if "sql" in lower or re.search(r"\bquery\b", lower):
        for pat, sql in _SQL:
            if re.search(pat, lower):
                return Layers("code", f"```sql\n{sql}\n```",
                              "Column and table names are assumptions; adjust them to your schema.",
                              "An index on the filtered or grouped column keeps this fast on large tables.")
    if re.search(r"\bregex\b|regular expression", lower):
        for key, pattern, detail, extra in _REGEX:
            if key in lower:
                return Layers("code", f"```\n{pattern}\n```", detail, extra)
    if re.search(r"\bcss\b", lower) and "center" in lower:
        return Layers("code", "```css\n.parent {\n  display: flex;\n  justify-content: center;\n  align-items: center;\n}\n```",
                      "Flexbox centers the child on both axes; the parent needs a height for vertical centering to show.",
                      "`display: grid; place-items: center;` is an equally short alternative.")
    if re.search(r"\bbash\b|shell command", lower) and ".log" in lower:
        return Layers("code", "```bash\nfind . -type f -name \"*.log\" -size +10M\n```",
                      "`-size +10M` matches files larger than 10 MiB.",
                      "Add `-exec ls -lh {} +` to see the sizes.")
    if not re.search(r"\b(write|function|code|implement|convert|fix|unit test)\b", lower):
        return None
    js = bool(re.search(r"javascript|\bjs\b|arrow function|typescript", lower))
    table = _JS if js else _PY
    lang = "javascript" if js else "python"
    for needle, key in _CODE_KEYS:
        if needle in lower and key in table:
            code = table[key]
            if key == "adds two numbers":
                code = "import pytest\n\n\n" + code
            return Layers(
                "code",
                f"```{lang}\n{code}\n```",
                "The function handles the common edge cases (empty input or invalid values) explicitly.",
                "Complexity is linear in the input size. Add a couple of unit tests with edge cases before using it.",
            )
    if "fix the bug" in lower and "range(10)" in lower:
        return Layers("code", "```python\nfor i in range(10):\n    print(i)\n```",
                      "The `for` statement was missing its colon, and the body needs to be indented.",
                      "Python raises a SyntaxError at the missing colon, which is a good first place to look.")
    return None


# -------------------------------------------------------------- proofs

_PROOFS = [
    (r"infinitely many prime",
     "Suppose there are finitely many primes p1, ..., pn. Let N = p1 x p2 x ... x pn + 1. N leaves remainder 1 when divided by every pi, so none of them divides N. But N > 1 has at least one prime factor, which must be a prime not in the list. That contradicts the assumption, so there are infinitely many primes.",
     "Step by step: (1) assume the opposite; (2) build N from all the primes; (3) show no listed prime divides N; (4) conclude N has a prime factor outside the list.",
     "Note that N itself need not be prime (2x3x5x7x11x13 + 1 = 30031 = 59 x 509); the argument only needs a new prime factor."),
    (r"first n odd numbers",
     "Claim: 1 + 3 + ... + (2n - 1) = n^2. Base case: n = 1 gives 1 = 1^2. Inductive step: if the sum of the first k odd numbers is k^2, adding the next one gives k^2 + (2k + 1) = (k + 1)^2. So the claim holds for all n >= 1.",
     "Each step: the base case anchors the chain, the inductive hypothesis assumes it for k, and the algebra shows it then holds for k + 1.",
     "Geometric view: each odd number adds an L-shaped layer that grows a k x k square into a (k + 1) x (k + 1) square."),
    (r"square root of 2 is irrational",
     "Suppose sqrt(2) = a/b in lowest terms. Then a^2 = 2b^2, so a^2 is even and a is even: a = 2c. Then 4c^2 = 2b^2, so b^2 = 2c^2 and b is even too. Both even contradicts lowest terms, so sqrt(2) is irrational.",
     "Proof by contradiction works because assuming the statement is false leads to a logical impossibility.",
     "The same argument works for the square root of any prime."),
]


# -------------------------------------------------------- multi-part tasks

def _parts(prompt: str) -> list[str]:
    """Pull the enumerated sub-topics out of a long prompt ("covering A, B, and C")."""
    text = prompt.strip().rstrip(".")
    m = re.search(r"\b(covering|including|include|considering|cover|weighing|with|:)\s+(.+)$", text, flags=re.I)
    tail = m.group(2) if m else ""
    pieces: list[str] = []
    if tail:
        for chunk in re.split(r",|;|\band\b|\bthen\b", tail):
            chunk = chunk.strip(" .")
            if 2 < len(chunk) < 90:
                pieces.append(chunk)
    pieces.extend(
        m2.group(2).strip()
        for m2 in re.finditer(r"\b(first|then|finally)\b,?\s+([^,.;]+)", text, flags=re.I)
    )
    seen: list[str] = []
    for p in pieces:
        if p.lower() not in (s.lower() for s in seen):
            seen.append(p)
    return seen[:7]


def _outline(prompt: str) -> Layers:
    goal = _sentences(prompt)[0].rstrip(".") if _sentences(prompt) else prompt
    goal = re.split(r",\s*(covering|including|considering)\b", goal, flags=re.I)[0]
    parts = _parts(prompt) or ["requirements and constraints", "options", "recommendation"]
    core_lines = [f"Plan for: {goal[:1].lower() + goal[1:]}."]
    core_lines += [f"{i}. {_cap(p)}" for i, p in enumerate(parts, 1)]
    detail_lines = ["How to approach each part:"]
    detail_lines.extend(
        f"- {_cap(p)}: state the requirement, list two realistic options, and pick one with a reason."
        for p in parts
    )
    extra = (
        "Trade-offs: favour the simplest option that meets the stated load and risk, and write down "
        "what would make you revisit it.\n"
        "Next steps: validate the riskiest assumption first with a small prototype or measurement, then expand."
    )
    return Layers("analysis", "\n".join(core_lines), "\n".join(detail_lines), extra)


# ------------------------------------------------------------- creative

def _creative(prompt: str) -> Layers | None:
    lower = prompt.lower()
    topic = _topic(prompt)
    if "haiku" in lower:
        subject = re.sub(r".*haiku about\s*", "", prompt, flags=re.I).rstrip(".?!") or "the season"
        return Layers("creative", f"Quiet {subject} fall\ndrifting on the evening wind\nthe year exhales slow",
                      "Five, seven and five syllables, with a seasonal image as haiku tradition expects.",
                      "A variation could end on a sound instead of an image.")
    if "limerick" in lower:
        return Layers("creative",
                      "A cat with a taste for dark roast\nwould wake before dawn like a ghost.\nShe'd knock down the mug,\ngive the carpet a hug,\nthen nap with the steam from her toast.",
                      "AABBA rhyme with the usual bouncing rhythm.",
                      "A punchier last line could land the joke on the cat's jitteriness.")
    if "tagline" in lower or re.search(r"\bname\b.*\b(bakery|shop|product|company)\b", lower):
        product = re.sub(r".*(tagline|name and tagline) for (a |an |the )?", "", prompt, flags=re.I).rstrip(".?!")
        return Layers("creative", f"\"{_cap(product)}: made to be used again and again.\"",
                      "Short, concrete and easy to remember.",
                      "Alternatives: \"Good things, every day.\" or \"Small choice, lasting difference.\"")
    if re.search(r"\b(email|note|message|letter|bio|description|paragraph)\b", lower) and re.search(
        r"\b(draft|write|compose)\b", lower
    ):
        if "decline" in lower:
            body = ("Subject: Friday meeting\n\nHi [Name],\n\nThank you for the invitation. Unfortunately I can't attend on Friday. "
                    "If it helps, I'm happy to review the notes afterwards or meet another day.\n\nBest regards,\n[Your name]")
        elif "day off" in lower:
            body = ("Subject: Day off request for Monday\n\nHi [Manager],\n\nI'd like to request a day off next Monday. "
                    "My current work is on track and I'll make sure anything urgent is covered before I leave.\n\nThank you,\n[Your name]")
        elif "apolog" in lower:
            body = ("Hi [Customer name],\n\nI'm sorry your order arrived late. That's not the experience we want you to have. "
                    "We've looked into the delay and, as a thank-you for your patience, [offer].\n\nKind regards,\n[Your name]")
        elif "thank" in lower:
            body = ("Hi [Name],\n\nThank you for your help on the project. Your support made a real difference "
                    "and I appreciated how generous you were with your time.\n\nThanks again,\n[Your name]")
        elif "motivat" in lower:
            body = ("Team, we missed this deadline, and that's on all of us to learn from, not to dwell on. "
                    "We know what slowed us down. Let's fix that, set a realistic new date, and get this done together.")
        elif "bio" in lower:
            body = ("[Name] is a freelance graphic designer who helps small businesses look as good as their work. "
                    "Services include brand identity, packaging and web graphics. Clients value clear communication and on-time delivery.")
        elif "product description" in lower or "description" in lower:
            body = (f"Meet the {topic}: built to last, easy to clean and made for every day. "
                    "It keeps drinks cold for hours and fits most cup holders.")
        elif "cover letter" in lower:
            body = ("I'm excited to apply for the Junior Data Analyst role. I enjoy turning messy data into clear answers, "
                    "and in recent projects I used SQL and Python to build reports that people actually used.")
        else:
            body = f"Hi [Name],\n\n[Two or three sentences about {topic}.]\n\nBest,\n[Your name]"
        return Layers("writing", body, "Placeholders in brackets should be replaced with real details.",
                      "Keep it under 120 words; shorter messages get read and answered faster.")
    return None


# ------------------------------------------------------------------ main

def build_layers(prompt: str) -> Layers:
    text = prompt.strip()
    lower = text.lower()

    if re.fullmatch(r"(thanks|thank you|thx|great|ok|okay|cheers)[\s,!.]*.*", lower) and len(lower) < 60 and "translate" not in lower:
        return Layers("chat", "You're welcome. Glad it helped.")

    long_prompt = len(text) > 140 or len(_sentences(text)) > 1
    if not long_prompt:
        for pattern, answer in FACTS:
            if re.search(pattern, lower):
                return Layers("fact", answer)
        arith = _arithmetic(text)
        if arith:
            return Layers("math", arith, "", "")

    if "translate" in lower or re.search(r"\bin (french|spanish|italian|german)\b", lower):
        for phrase, lang, answer in TRANSLATIONS:
            if phrase in lower and lang in lower:
                return Layers("translation", answer)
        if not long_prompt:
            return Layers("translation", "The simulated provider only knows a few stock phrases, so it cannot translate this one.")

    for pattern, core, detail, extra in _PROOFS:
        if re.search(pattern, lower):
            return Layers("proof", core, detail, extra)

    rewrite = _rewrite(text)
    if rewrite:
        return rewrite

    code = _code(text)
    if code and not long_prompt:
        return code

    if long_prompt and re.search(
        r"\b(design|analy[sz]e|evaluate|compare|plan|outline|assess|develop|build|implement|migrate|debug|derive|critically|write a (detailed|step)|explain step by step|walk through|first)\b",
        lower,
    ):
        layers = _outline(text)
        if code:
            layers.detail = code.core + "\n\n" + layers.detail
        return layers

    if code:
        return code

    for pattern, core, detail, extra in GLOSSARY:
        if re.search(pattern, lower):
            return Layers("explanation", core, detail, extra)

    for pattern, items in LISTS:
        if re.search(pattern, lower):
            n = None
            num = re.search(r"\b(\d+|two|three|four|five|six|seven|eight|ten)\b", lower)
            if num:
                n = NUMBER_WORDS.get(num.group(1)) or (int(num.group(1)) if num.group(1).isdigit() else None)
            count = min(len(items), n or len(items))
            core = "\n".join(f"{i}. {item}" for i, item in enumerate(items[:count], 1))
            return Layers("list", core, "Pick the ones that fit your situation; they are ordered by impact.",
                          "Revisit the list after trying a couple of them and keep what worked.")

    creative = _creative(text)
    if creative:
        return creative

    if lower.startswith("summarize") or "summarise" in lower or "summary" in lower:
        source = _after_colon(text)
        if source:
            bullets = "\n".join(f"- {s.rstrip('.')}" for s in _sentences(source))
            return Layers("summary", bullets, "Each bullet keeps one fact from the original.",
                          "Action items are the ones with a time or an owner attached.")
        topic = _topic(text)
        return Layers("summary", f"Summary of {topic}: the main points, in order of importance.",
                      "A real model would state each point in one or two sentences.",
                      "It would end with the single most important takeaway.")

    if long_prompt:
        return _outline(text)

    topic = _topic(text)
    return Layers(
        "explanation",
        f"{_cap(topic)}: a real model would give a one-sentence definition here.",
        f"It would then explain how {topic} works and give one concrete example.",
        "It would finish with common misconceptions or limits worth knowing.",
    )


def compose(prompt: str, tier: str) -> str:
    layers = build_layers(prompt)
    parts = [label_line(TIER_MODEL[tier]), layers.core]
    if tier in ("medium", "complex") and layers.detail:
        parts.append(layers.detail)
    if tier == "complex" and layers.extra:
        parts.append(layers.extra)
    return "\n\n".join(p for p in parts if p)


def strip_label(text: str) -> str:
    """Remove the simulated label line (used by the similarity check)."""
    lines = text.split("\n", 1)
    if lines and lines[0].startswith("[Simulated answer"):
        return lines[1].lstrip() if len(lines) > 1 else ""
    return text
