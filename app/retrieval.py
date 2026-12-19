from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.models import InquiryIn


def _doc(title: str, description: str, services: list, standards: list) -> str:
    return " ".join([title, description, *services, *standards])


def retrieve(inq: InquiryIn, quotes: list[dict], k: int = 3) -> list[dict]:
    docs = [_doc(q["title"], q["description"], q["services"], q["standards"]) for q in quotes]
    query = _doc("", inq.description, inq.services, inq.standards)
    m = TfidfVectorizer().fit_transform(docs + [query])
    sims = cosine_similarity(m[-1], m[:-1])[0]
    # best first; ties broken by quote id for determinism
    ranked = sorted(range(len(quotes)), key=lambda i: (-sims[i], quotes[i]["id"]))
    picked: list[int] = []
    for s in inq.services:  # guarantee coverage: best quote per requested service
        best = next((i for i in ranked if s in quotes[i]["services"]), None)
        if best is not None and best not in picked:
            picked.append(best)
    want = max(k, len(inq.services))
    picked += [i for i in ranked if i not in picked][: max(0, want - len(picked))]
    return [quotes[i] for i in picked]
