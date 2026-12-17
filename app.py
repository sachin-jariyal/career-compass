import json
import re
import zipfile
from datetime import datetime, timezone
from io import BytesIO
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 8765
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
MAX_RESUME_BYTES = 5 * 1024 * 1024
MAX_RESUME_TEXT_LENGTH = 500_000
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SKILLS = (
    "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "Go", "Rust",
    "React", "Node.js", "Angular", "Vue.js", "HTML", "CSS", "SQL",
    "PostgreSQL", "MySQL", "MongoDB", "AWS", "Azure", "Google Cloud",
    "Docker", "Kubernetes", "Linux", "Git", "Excel", "Power BI", "Tableau",
    "Figma", "Salesforce", "Machine Learning", "TensorFlow", "PyTorch",
    "Data Analysis", "Project Management", "Agile", "Scrum", "SEO",
    "Google Analytics", "Financial Modeling", "Customer Success",
)
ROLE_TITLES = (
    "machine learning engineer", "site reliability engineer", "software engineer",
    "software developer", "full stack developer", "full-stack developer",
    "frontend developer", "front-end developer", "backend developer",
    "back-end developer", "data scientist", "data analyst", "business analyst",
    "product manager", "project manager", "devops engineer", "cloud engineer",
    "cybersecurity analyst", "quality assurance engineer", "qa engineer",
    "ux designer", "ui designer", "graphic designer", "marketing manager",
    "sales manager", "customer success manager", "financial analyst",
    "accountant", "hr manager", "operations manager",
)
COUNTRIES = (
    "United Arab Emirates", "United States", "United Kingdom", "New Zealand",
    "South Africa", "United States of America", "India", "Canada", "Australia",
    "Germany", "France", "Singapore", "Ireland", "Netherlands", "Switzerland",
    "Sweden", "Spain", "Italy", "Japan", "Brazil", "Malaysia", "Indonesia",
    "Nigeria", "Kenya", "Philippines", "Pakistan", "Bangladesh", "Sri Lanka",
    "USA", "UK", "UAE",
)
JOB_TYPE_LABELS = {
    "full-time": "Full-time",
    "part-time": "Part-time",
    "contract": "Contract",
    "temporary": "Temporary",
    "internship": "Internship",
    "freelance": "Freelance",
}


class ResumeParseError(Exception):
    pass


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def plain_text(value):
    parser = TextExtractor()
    parser.feed(value or "")
    return re.sub(r"\s+", " ", " ".join(parser.parts)).strip()


def normalize_job_types(values):
    if not isinstance(values, (list, tuple, set)):
        values = [values]
    normalized = set()
    for value in values:
        text = re.sub(r"[_-]+", " ", str(value or "").casefold())
        if re.search(r"\bfull\s*time\b|\bpermanent\b", text):
            normalized.add("full-time")
        if re.search(r"\bpart\s*time\b", text):
            normalized.add("part-time")
        if re.search(r"\bintern(ship)?\b", text):
            normalized.add("internship")
        if re.search(r"\bcontract(or)?\b|\bfixed\s*term\b", text):
            normalized.add("contract")
        if re.search(r"\btemporary\b|\btemp\b|\bseasonal\b", text):
            normalized.add("temporary")
        if re.search(r"\bfreelance\b|\bfreelancer\b", text):
            normalized.add("freelance")
    return [job_type for job_type in JOB_TYPE_LABELS if job_type in normalized]


def extract_resume_text(extension, content):
    if extension == ".txt":
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("cp1252")
    elif extension == ".docx":
        try:
            with zipfile.ZipFile(BytesIO(content)) as archive:
                document = archive.getinfo("word/document.xml")
                if document.file_size > 10 * 1024 * 1024:
                    raise ResumeParseError("The DOCX document contains too much text to import.")
                root = ElementTree.fromstring(archive.read(document))
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as error:
            raise ResumeParseError("Could not read this DOCX file. Try exporting it again.") from error
        paragraphs = []
        for paragraph in root.iter(WORD_NS + "p"):
            value = "".join(node.text or "" for node in paragraph.iter(WORD_NS + "t"))
            if value.strip():
                paragraphs.append(value)
        text = "\n".join(paragraphs)
    elif extension == ".pdf":
        try:
            from pypdf import PdfReader
            from pypdf.errors import PdfReadError
        except ModuleNotFoundError as error:
            raise ResumeParseError("PDF import needs pypdf. Run: python -m pip install -r requirements.txt") from error
        try:
            reader = PdfReader(BytesIO(content), strict=False)
            if reader.is_encrypted:
                raise ResumeParseError("This PDF is password-protected. Export an unlocked copy first.")
            if len(reader.pages) > 40:
                raise ResumeParseError("This PDF has more than 40 pages; upload a shorter resume.")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        except (PdfReadError, ValueError, OSError) as error:
            raise ResumeParseError("Could not read this PDF. Try exporting it again as a text-based PDF.") from error
        if not text.strip():
            raise ResumeParseError("This PDF has no selectable text. Use OCR/export it as text, DOCX, or TXT.")
    else:
        raise ResumeParseError("Use a PDF, DOCX, or TXT resume.")

    text = text.replace("\x00", "").strip()
    if not text:
        raise ResumeParseError("No readable text was found in that file.")
    if len(text) > MAX_RESUME_TEXT_LENGTH:
        raise ResumeParseError("The extracted resume text is too long to save in this browser.")
    return text


def extract_resume_details(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    email_match = re.search(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", text, re.IGNORECASE)
    phone_match = re.search(r"(?<!\w)\+?[\d][\d\s().-]{7,}\d(?!\w)", text)
    phone = ""
    if phone_match:
        candidate = phone_match.group(0).strip()
        digits = re.sub(r"\D", "", candidate)
        if 9 <= len(digits) <= 15:
            phone = candidate

    name = ""
    excluded_names = {"resume", "curriculum vitae", "professional profile", "about me"}
    for line in lines[:8]:
        if (
            len(line) <= 60
            and len(line.split()) <= 6
            and not re.search(r"[@\d:/\\]", line)
            and line.casefold() not in excluded_names
            and re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ' .-]+", line)
        ):
            name = line.strip(" .-")
            break

    location_match = re.search(r"(?im)^\s*(?:location|based in|address)\s*[:|-]\s*([^\r\n]{2,70})", text)
    location = location_match.group(1).strip(" ,") if location_match else ""
    if not location:
        for country in sorted(COUNTRIES, key=len, reverse=True):
            if re.search(r"(?<!\w)" + re.escape(country) + r"(?!\w)", text, re.IGNORECASE):
                location = country
                break

    lower_text = text.casefold()
    skills = [
        skill for skill in SKILLS
        if re.search(r"(?<!\w)" + re.escape(skill.casefold()) + r"(?!\w)", lower_text)
    ]
    suggested_role = ""
    for line in lines[:35]:
        lowered_line = line.casefold()
        for role in ROLE_TITLES:
            if re.search(r"(?<!\w)" + re.escape(role) + r"(?!\w)", lowered_line):
                suggested_role = role.title()
                break
        if suggested_role:
            break
    suggested_query = suggested_role or " ".join(skills[:3])

    return {
        "name": name,
        "email": email_match.group(0) if email_match else "",
        "phone": phone,
        "location": location,
        "skills": skills[:20],
        "suggested_role": suggested_role,
        "suggested_query": suggested_query,
    }


def fetch_json(url):
    request = Request(
        url,
        headers={
            "User-Agent": "LocalJobSearch/1.0 (personal job search)",
            "Accept": "application/json",
        },
    )
    with urlopen(request, timeout=18) as response:
        body = response.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError("Job board response was too large.")
    return json.loads(body.decode("utf-8"))


def remotive_jobs(query):
    params = {"limit": 50}
    if query:
        params["search"] = query
    data = fetch_json("https://remotive.com/api/remote-jobs?" + urlencode(params))
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ValueError("Unexpected response from Remotive.")
    jobs = []
    for item in data.get("jobs", []):
        if not isinstance(item, dict):
            continue
        jobs.append(
            {
                "id": "remotive:" + str(item.get("id", "")),
                "title": item.get("title", ""),
                "company": item.get("company_name", ""),
                "location": item.get("candidate_required_location", "") or "Remote",
                "remote": True,
                "url": item.get("url", ""),
                "description": plain_text(item.get("description", "")),
                "date": item.get("publication_date", ""),
                "source": "Remotive",
                "source_url": "https://remotive.com/remote-jobs",
                "tags": [item.get("category", "")],
                "job_types": normalize_job_types(item.get("job_type")),
                "salary": item.get("salary", ""),
            }
        )
    return jobs


def arbeitnow_jobs():
    data = fetch_json("https://www.arbeitnow.com/api/job-board-api")
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise ValueError("Unexpected response from Arbeitnow.")
    jobs = []
    for item in data.get("data", []):
        if not isinstance(item, dict):
            continue
        tags = item.get("tags", [])
        if not isinstance(tags, list):
            tags = [str(tags)]
        jobs.append(
            {
                "id": "arbeitnow:" + str(item.get("slug", item.get("url", ""))),
                "title": item.get("title", ""),
                "company": item.get("company_name", ""),
                "location": item.get("location", "") or ("Remote" if item.get("remote") else ""),
                "remote": bool(item.get("remote")),
                "url": item.get("url", ""),
                "description": plain_text(item.get("description", "")),
                "date": item.get("created_at", ""),
                "source": "Arbeitnow",
                "source_url": "https://www.arbeitnow.com/jobs",
                "tags": tags,
                "job_types": normalize_job_types(item.get("job_types")),
                "salary": "",
            }
        )
    return jobs


def jobicy_jobs(query):
    params = {"count": 100}
    if query:
        params["tag"] = query[:140]
    data = fetch_json("https://jobicy.com/api/jobs?" + urlencode(params))
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ValueError("Unexpected response from Jobicy.")
    jobs = []
    for item in data["jobs"]:
        if not isinstance(item, dict):
            continue
        industries = item.get("jobIndustry", [])
        if not isinstance(industries, list):
            industries = [str(industries)]
        jobs.append(
            {
                "id": "jobicy:" + str(item.get("id", "")),
                "title": item.get("jobTitle", ""),
                "company": item.get("companyName", ""),
                "location": item.get("jobGeo", "") or "Remote (eligibility not listed)",
                "remote": True,
                "url": item.get("url", ""),
                "description": plain_text(item.get("jobDescription", "") or item.get("jobExcerpt", "")),
                "date": item.get("pubDate", ""),
                "source": "Jobicy",
                "source_url": "https://jobicy.com/jobs",
                "tags": industries,
                "job_types": normalize_job_types(item.get("jobType") or item.get("jobTypeSlugs")),
                "salary": item.get("annualSalary", "") or "",
            }
        )
    return jobs


def remoteok_jobs():
    data = fetch_json("https://remoteok.com/api")
    if not isinstance(data, list):
        raise ValueError("Unexpected response from Remote OK.")
    jobs = []
    for item in data:
        if not isinstance(item, dict) or not item.get("id") or not item.get("position"):
            continue
        slug = str(item.get("slug", "")).strip("/")
        if not slug:
            continue
        tags = item.get("tags", [])
        if not isinstance(tags, list):
            tags = [str(tags)]
        salary = ""
        if item.get("salary_min") or item.get("salary_max"):
            salary = "%s - %s" % (item.get("salary_min", ""), item.get("salary_max", ""))
        jobs.append(
            {
                "id": "remoteok:" + str(item.get("id", "")),
                "title": item.get("position", ""),
                "company": item.get("company", ""),
                "location": item.get("location", "") or "Remote (eligibility not listed)",
                "remote": True,
                "url": "https://remoteok.com/remote-jobs/" + slug,
                "description": plain_text(item.get("description", "")),
                "date": item.get("date", ""),
                "source": "Remote OK",
                "source_url": "https://remoteok.com",
                "tags": tags,
                "job_types": normalize_job_types(
                    item.get("job_type") or item.get("jobType") or item.get("type")
                ),
                "salary": salary,
            }
        )
    return jobs


def valid_job_url(value):
    parsed = urlparse(value or "")
    return parsed.scheme == "https" and parsed.netloc


def find_jobs(query, location, job_type=""):
    results = []
    errors = []
    for source_name, source in (
        ("Remotive", lambda: remotive_jobs(query)),
        ("Arbeitnow", arbeitnow_jobs),
        ("Jobicy", lambda: jobicy_jobs(query)),
        ("Remote OK", remoteok_jobs),
    ):
        try:
            results.extend(source())
        except (URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError, TypeError) as error:
            errors.append(source_name + ": " + str(error))

    words = [word.lower() for word in re.findall(r"[\w+#.]+", query) if len(word) > 1]
    location_words = [word.lower() for word in re.findall(r"[\w-]+", location) if len(word) > 1]
    filtered = {}
    seen_urls = set()
    for job in results:
        if not valid_job_url(job["url"]):
            continue
        job_url = job["url"].rstrip("/").lower()
        if job_url in seen_urls:
            continue
        seen_urls.add(job_url)
        searchable = " ".join(
            [job["title"], job["company"], job["description"], " ".join(job["tags"])]
        ).lower()
        matched = sum(1 for word in words if word in searchable)
        if words and matched == 0:
            continue
        location_text = job["location"].lower()
        if location_words:
            global_locations = ("worldwide", "anywhere", "all countries", "global", "everywhere")
            location_is_global = any(term in location_text for term in global_locations)
            location_matches = any(word in location_text for word in location_words)
            if not (location_matches or location_is_global):
                continue
        if job_type and job_type not in job.get("job_types", []):
            continue
        job["relevance"] = matched
        filtered.setdefault(job["source"], []).append(job)

    def sort_key(job):
        try:
            date = datetime.fromisoformat(str(job.get("date") or "").replace("Z", "+00:00"))
            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)
            timestamp = date.timestamp()
        except (TypeError, ValueError, OverflowError):
            timestamp = 0
        return (job["relevance"], timestamp)

    for source_jobs in filtered.values():
        source_jobs.sort(key=sort_key, reverse=True)
    ordered = []
    source_names = list(filtered)
    while len(ordered) < 60 and source_names:
        remaining_sources = []
        for source_name in source_names:
            if len(ordered) >= 60:
                break
            source_jobs = filtered[source_name]
            if source_jobs:
                ordered.append(source_jobs.pop(0))
                if source_jobs:
                    remaining_sources.append(source_name)
        source_names = remaining_sources
    return ordered, errors


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/jobs":
            params = parse_qs(parsed.query)
            query = params.get("q", [""])[0][:120].strip()
            location = params.get("location", [""])[0][:100].strip()
            job_type = params.get("type", [""])[0].strip().lower()
            if job_type and job_type not in JOB_TYPE_LABELS:
                self.send_json(400, {"error": "Unsupported job type filter."})
                return
            jobs, errors = find_jobs(query, location, job_type)
            if errors and not jobs:
                self.send_json(502, {"error": "Job boards could not be reached.", "details": errors})
            else:
                self.send_json(200, {"jobs": jobs, "warnings": errors})
            return

        relative = "index.html" if parsed.path == "/" else parsed.path.lstrip("/")
        target = (ROOT / relative).resolve()
        if ROOT not in target.parents or not target.is_file():
            self.send_error(404)
            return
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
        }.get(target.suffix.lower(), "application/octet-stream")
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/resume":
            self.send_json(404, {"error": "Not found."})
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(400, {"error": "Invalid upload size."})
            return
        if content_length <= 0:
            self.send_json(400, {"error": "The uploaded file is empty."})
            return
        if content_length > MAX_RESUME_BYTES:
            self.send_json(413, {"error": "Resume uploads must be 5 MB or smaller."})
            return

        extension = self.headers.get("X-Resume-Extension", "").lower()
        if extension not in {".pdf", ".docx", ".txt"}:
            self.send_json(415, {"error": "Upload a PDF, DOCX, or TXT resume."})
            return
        content = self.rfile.read(content_length)
        if len(content) != content_length:
            self.send_json(400, {"error": "The upload was incomplete. Please try again."})
            return
        try:
            text = extract_resume_text(extension, content)
        except ResumeParseError as error:
            self.send_json(422, {"error": str(error)})
            return
        self.send_json(200, {"text": text, "details": extract_resume_details(text)})

    def log_message(self, format_string, *args):
        print("%s - %s" % (self.address_string(), format_string % args))


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print("Open http://%s:%s to use your local job assistant." % (HOST, PORT))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
