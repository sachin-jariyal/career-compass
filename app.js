const PROFILE_KEY = "career-compass.profile.v1";
const SEARCH_KEY = "career-compass.search.v1";
const elements = {
  name: document.querySelector("#profileName"),
  profile: document.querySelector("#profileText"),
  file: document.querySelector("#resumeFile"),
  uploadLabel: document.querySelector("#resumeUploadLabel"),
  extractionSummary: document.querySelector("#extractionSummary"),
  saveStatus: document.querySelector("#saveStatus"),
  clearProfile: document.querySelector("#clearProfile"),
  form: document.querySelector("#searchForm"),
  query: document.querySelector("#query"),
  location: document.querySelector("#location"),
  jobType: document.querySelector("#jobType"),
  searchButton: document.querySelector("#searchButton"),
  list: document.querySelector("#jobsList"),
  notice: document.querySelector("#notice"),
  resultCount: document.querySelector("#resultCount"),
  resultsTitle: document.querySelector("#resultsTitle"),
  tailorPanel: document.querySelector("#tailorPanel"),
  tailorTitle: document.querySelector("#tailorTitle"),
  tailorCompany: document.querySelector("#tailorCompany"),
  coverage: document.querySelector("#coverageBadge"),
  matched: document.querySelector("#matchedKeywords"),
  missing: document.querySelector("#missingKeywords"),
  suggestion: document.querySelector("#tailoredSuggestion"),
  openApplication: document.querySelector("#openApplication"),
  copyProfile: document.querySelector("#copyProfile"),
  downloadNotes: document.querySelector("#downloadNotes"),
};

const STOP_WORDS = new Set(("the and for with from that this have your you are our will can all any per to of in on by an a or is as be at we it their they them who what when where how if not more less than about into over under across within using use used role job work team skills skill experience years year ability strong excellent good including preferred required qualifications responsibilities requirements").split(" "));
let selectedJob = null;
let debounceTimer;
let dailyRefreshTimer;

function readProfile() {
  try {
    const saved = JSON.parse(localStorage.getItem(PROFILE_KEY) || "{}");
    elements.name.value = typeof saved.name === "string" ? saved.name : "";
    elements.profile.value = typeof saved.profile === "string" ? saved.profile : "";
  } catch (error) {
    showNotice("Could not read the saved profile from this browser. You can still enter it again.", true);
  }
}

function saveProfile() {
  try {
    localStorage.setItem(PROFILE_KEY, JSON.stringify({
      name: elements.name.value,
      profile: elements.profile.value,
    }));
    elements.saveStatus.textContent = "Saved on this device";
  } catch (error) {
    elements.saveStatus.textContent = "Could not save — browser storage may be full";
  }
}

function showNotice(message, isError) {
  elements.notice.textContent = message;
  elements.notice.classList.toggle("error", Boolean(isError));
  elements.notice.hidden = !message;
}

function localDateKey() {
  const date = new Date();
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function saveSearchPreferences() {
  try {
    localStorage.setItem(SEARCH_KEY, JSON.stringify({
      query: elements.query.value.trim(),
      location: elements.location.value.trim(),
      jobType: elements.jobType.value,
    }));
  } catch {
    showNotice("Could not save this search in browser storage.", true);
  }
}

function scheduleDailyRefresh() {
  window.clearTimeout(dailyRefreshTimer);
  const now = new Date();
  const nextDay = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 0, 5);
  dailyRefreshTimer = window.setTimeout(() => {
    if (elements.query.value.trim()) searchJobs();
  }, Math.max(1000, nextDay.getTime() - now.getTime()));
}

function tokenize(value) {
  const counts = new Map();
  for (const word of value.toLowerCase().match(/[\p{L}\p{N}+#.]{3,}/gu) || []) {
    if (!STOP_WORDS.has(word)) counts.set(word, (counts.get(word) || 0) + 1);
  }
  return counts;
}

function formatDate(value) {
  if (!value) return "Date not provided";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date not provided";
  const days = Math.floor((Date.now() - date.getTime()) / 86400000);
  if (days <= 0) return "Posted today";
  if (days === 1) return "Posted yesterday";
  if (days < 30) return `Posted ${days} days ago`;
  return `Posted ${date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })}`;
}

function safeExternalUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

function makeTag(text, className) {
  const tag = document.createElement("span");
  tag.className = `tag ${className || ""}`.trim();
  tag.textContent = text;
  return tag;
}

function buildJobCard(job) {
  const card = document.createElement("article");
  card.className = "job-card";

  const topline = document.createElement("div");
  topline.className = "job-topline";
  const titleGroup = document.createElement("div");
  const title = document.createElement("h3");
  title.className = "job-title";
  title.textContent = job.title || "Untitled role";
  const company = document.createElement("p");
  company.className = "job-company";
  company.textContent = job.company || "Company not listed";
  titleGroup.append(title, company);
  topline.append(titleGroup);

  const meta = document.createElement("div");
  meta.className = "job-meta";
  meta.append(makeTag(job.location || "Location not listed", job.remote ? "remote" : ""));
  if (Array.isArray(job.job_types)) {
    for (const type of job.job_types) {
      const label = type.replace(/-/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
      meta.append(makeTag(label, ""));
    }
  }
  const sourceUrl = safeExternalUrl(job.source_url);
  if (sourceUrl) {
    const source = document.createElement("a");
    source.className = "tag source";
    source.href = sourceUrl;
    source.target = "_blank";
    source.rel = "noopener noreferrer";
    source.textContent = job.source || "Job board";
    meta.append(source);
  } else {
    meta.append(makeTag(job.source || "Job board", "source"));
  }
  if (Array.isArray(job.tags)) {
    for (const tag of job.tags.filter(Boolean).slice(0, 2)) meta.append(makeTag(tag, ""));
  }
  if (job.salary) meta.append(makeTag(job.salary, ""));

  const description = document.createElement("p");
  description.className = "job-description";
  description.textContent = job.description || "No description was provided in the public listing.";

  const footer = document.createElement("div");
  footer.className = "job-footer";
  const date = document.createElement("span");
  date.className = "job-date";
  date.textContent = formatDate(job.date);
  const actions = document.createElement("div");
  actions.className = "job-actions";
  const prepare = document.createElement("button");
  prepare.className = "tailor-button";
  prepare.type = "button";
  prepare.textContent = "Check fit & prepare";
  prepare.addEventListener("click", () => prepareApplication(job));
  const openUrl = safeExternalUrl(job.url);
  if (openUrl) {
    const open = document.createElement("a");
    open.className = "link-button";
    open.href = openUrl;
    open.target = "_blank";
    open.rel = "noopener noreferrer";
    open.textContent = "Apply in new tab ↗";
    actions.append(open);
  }
  actions.append(prepare);
  footer.append(date, actions);
  card.append(topline, meta, description, footer);
  return card;
}

async function searchJobs(event) {
  if (event) event.preventDefault();
  const query = elements.query.value.trim();
  const location = elements.location.value.trim();
  if (!query) {
    elements.query.focus();
    return;
  }
  saveSearchPreferences();
  elements.searchButton.disabled = true;
  elements.searchButton.textContent = "Searching…";
  elements.resultsTitle.textContent = `Searching for ${query}`;
  elements.resultCount.textContent = "";
  elements.list.replaceChildren(Object.assign(document.createElement("div"), {
    className: "loading",
    textContent: "Checking public job feeds…",
  }));
  showNotice("");
  elements.tailorPanel.hidden = true;
  try {
    const params = new URLSearchParams({
      q: query,
      location,
      type: elements.jobType.value,
    });
    const response = await fetch(`/api/jobs?${params.toString()}`);
    const data = await response.json();
    if (!response.ok) {
      throw new Error([data.error, ...(data.details || [])].filter(Boolean).join(" "));
    }
    renderJobs(data.jobs || [], data.warnings || [], query);
    try {
      localStorage.setItem(`${SEARCH_KEY}.lastRun`, localDateKey());
    } catch {
      showNotice("Search results loaded, but the daily refresh date could not be saved.", false);
    }
    scheduleDailyRefresh();
  } catch (error) {
    elements.resultsTitle.textContent = "Could not load openings";
    elements.list.replaceChildren();
    showNotice(`${error.message || "Job search failed."} Please try again later.`, true);
  } finally {
    elements.searchButton.disabled = false;
    elements.searchButton.innerHTML = "<span>⌕</span> Find jobs";
  }
}

function renderJobs(jobs, warnings, query) {
  elements.list.replaceChildren();
  elements.resultsTitle.textContent = `Openings matching “${query}”`;
  elements.resultCount.textContent = `${jobs.length} ${jobs.length === 1 ? "listing" : "listings"}`;
  if (warnings.length) showNotice(`Some job boards were unavailable: ${warnings.join(" · ")}`, false);
  if (!jobs.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state panel";
    const heading = document.createElement("h3");
    heading.textContent = "No matching listings found";
    const text = document.createElement("p");
    text.textContent = "Try a broader title or skill, or remove the location filter. Public feeds do not cover every country or employer.";
    empty.append(heading, text);
    elements.list.append(empty);
    return;
  }
  for (const job of jobs) elements.list.append(buildJobCard(job));
}

function renderChips(container, words, className) {
  container.replaceChildren();
  if (!words.length) {
    const none = document.createElement("span");
    none.className = "chip";
    none.textContent = className === "missing" ? "No extra terms identified" : "No exact keyword matches";
    container.append(none);
    return;
  }
  for (const word of words) {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.textContent = word;
    container.append(chip);
  }
}

function prepareApplication(job) {
  selectedJob = job;
  const profile = elements.profile.value.trim();
  const jobText = `${job.title} ${job.description || ""} ${(job.tags || []).join(" ")}`;
  const profileWords = tokenize(profile);
  const jobWords = tokenize(jobText);
  const rankedTerms = [...jobWords.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, 30)
    .map(([word]) => word);
  const matched = rankedTerms.filter((word) => profileWords.has(word));
  const missing = rankedTerms.filter((word) => !profileWords.has(word));
  const coverage = rankedTerms.length ? Math.round((matched.length / rankedTerms.length) * 100) : 0;
  const matchingLines = profile.split(/\r?\n/)
    .map((line, index) => ({
      text: line.trim(),
      index,
      count: matched.filter((word) => tokenize(line).has(word)).length,
    }))
    .filter((line) => line.text.length >= 20 && line.count > 0)
    .sort((a, b) => b.count - a.count || a.index - b.index)
    .slice(0, 5)
    .map((line) => line.text);
  selectedJob.matchingLines = matchingLines;

  elements.tailorTitle.textContent = job.title || "Untitled role";
  elements.tailorCompany.textContent = job.company || "Company not listed";
  elements.coverage.textContent = profile ? `${coverage}% keyword coverage` : "Add profile to compare";
  renderChips(elements.matched, matched.slice(0, 12), "matched");
  renderChips(elements.missing, missing.slice(0, 12), "missing");

  elements.suggestion.replaceChildren();
  if (!profile) {
    elements.suggestion.textContent = "Add your resume or profile text to see exact keyword overlaps and relevant experience to emphasize.";
  } else if (matched.length) {
    const strong = document.createElement("strong");
    strong.textContent = "Existing lines to review and emphasize:";
    elements.suggestion.append(strong);
    if (matchingLines.length) {
      const list = document.createElement("ul");
      for (const line of matchingLines) {
        const item = document.createElement("li");
        item.textContent = line.length > 350 ? `${line.slice(0, 347)}…` : line;
        list.append(item);
      }
      elements.suggestion.append(list);
    } else {
      const text = document.createElement("p");
      text.textContent = "Your profile contains matching terms, but no complete experience lines matched. Review the existing examples in your resume for truthful evidence.";
      elements.suggestion.append(text);
    }
  } else {
    elements.suggestion.textContent = "No exact keyword overlap was found. Review the job carefully; related experience may use different wording. Do not add terms unless they are accurate.";
  }

  const url = safeExternalUrl(job.url);
  if (url) {
    elements.openApplication.href = url;
    elements.openApplication.textContent = "Apply in new tab ↗";
    elements.openApplication.hidden = false;
  } else {
    elements.openApplication.hidden = true;
  }
  elements.tailorPanel.hidden = false;
  elements.tailorPanel.scrollIntoView({ behavior: "smooth", block: "start" });
}

function makeNotes() {
  if (!selectedJob) return "";
  const matched = [...elements.matched.querySelectorAll(".chip")].map((item) => item.textContent);
  const missing = [...elements.missing.querySelectorAll(".chip")].map((item) => item.textContent);
  return [
    `Application tailoring notes — ${selectedJob.title}`,
    `Company: ${selectedJob.company || "Not listed"}`,
    `Source: ${selectedJob.source || "Public job feed"}`,
    `Job listing: ${selectedJob.url}`,
    "",
    "Exact terms already found in your profile (verify context):",
    matched.join(", ") || "None identified",
    "",
    "Existing profile lines with the most exact keyword overlap (review for context):",
    ...(selectedJob.matchingLines && selectedJob.matchingLines.length
      ? selectedJob.matchingLines.map((line) => `- ${line}`)
      : ["None identified"]),
    "",
    "Terms in the description not found in your profile (do not add unless accurate):",
    missing.join(", ") || "None identified",
    "",
    "This is a simple keyword comparison, not an ATS score or hiring prediction.",
    "Review the original job description, tailor truthfully, and check every application answer before submitting.",
  ].join("\n");
}

elements.name.addEventListener("input", saveProfile);
elements.profile.addEventListener("input", saveProfile);
elements.form.addEventListener("submit", searchJobs);
elements.file.addEventListener("change", async () => {
  const file = elements.file.files && elements.file.files[0];
  if (!file) return;
  if (file.size > 5 * 1024 * 1024) {
    showNotice("Please choose a resume no larger than 5 MB.", true);
    elements.file.value = "";
    return;
  }
  const extension = file.name.match(/\.(pdf|docx|txt)$/i);
  if (!extension) {
    showNotice("Please choose a PDF, DOCX, or TXT resume.", true);
    elements.file.value = "";
    return;
  }
  elements.uploadLabel.textContent = "Reading resume…";
  elements.extractionSummary.hidden = true;
  try {
    const response = await fetch("/api/resume", {
      method: "POST",
      headers: {
        "Content-Type": "application/octet-stream",
        "X-Resume-Extension": `.${extension[1].toLowerCase()}`,
      },
      body: file,
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Resume import failed.");
    const details = data.details || {};
    elements.profile.value = data.text;
    if (details.name) elements.name.value = details.name;
    if (details.suggested_query) elements.query.value = details.suggested_query;
    if (details.location) elements.location.value = details.location;

    const summary = [
      `Name: ${details.name || "not detected"}`,
      `Email: ${details.email || "not detected"}`,
      `Phone: ${details.phone || "not detected"}`,
      `Location: ${details.location || "not detected"}`,
      `Suggested search: ${details.suggested_query || "not detected"}`,
      `Recognized skills: ${(details.skills || []).join(", ") || "none detected"}`,
    ];
    elements.extractionSummary.textContent = summary.join(" · ");
    elements.extractionSummary.hidden = false;
    saveProfile();
    saveSearchPreferences();
    showNotice(`${file.name} imported. Check the extracted profile and suggested search before using them.`, false);
  } catch (error) {
    showNotice(error.message || "Could not read that file. Try exporting it as PDF, DOCX, or TXT.", true);
  } finally {
    elements.uploadLabel.textContent = "Upload resume (PDF, DOCX, TXT)";
    elements.file.value = "";
  }
});
elements.clearProfile.addEventListener("click", () => {
  if (!window.confirm("Clear the resume and name saved in this browser?")) return;
  elements.name.value = "";
  elements.profile.value = "";
  localStorage.removeItem(PROFILE_KEY);
  elements.saveStatus.textContent = "Profile cleared";
  elements.tailorPanel.hidden = true;
});
elements.copyProfile.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(elements.profile.value);
    elements.copyProfile.textContent = "Copied";
    setTimeout(() => { elements.copyProfile.textContent = "Copy your profile text"; }, 1600);
  } catch {
    showNotice("Clipboard access was blocked. Select and copy the profile text from the box instead.", true);
  }
});
elements.downloadNotes.addEventListener("click", () => {
  if (!selectedJob) return;
  const blob = new Blob([makeNotes()], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "application-tailoring-notes.txt";
  link.click();
  URL.revokeObjectURL(url);
});
elements.query.addEventListener("input", () => {
  saveSearchPreferences();
  window.clearTimeout(debounceTimer);
  if (elements.query.value.trim().length >= 3) {
    debounceTimer = window.setTimeout(() => searchJobs(), 800);
  }
});

readProfile();
try {
  const savedSearch = JSON.parse(localStorage.getItem(SEARCH_KEY) || "{}");
  if (typeof savedSearch.query === "string" && savedSearch.query.trim()) {
    elements.query.value = savedSearch.query;
    elements.location.value = typeof savedSearch.location === "string" ? savedSearch.location : "";
    elements.jobType.value = typeof savedSearch.jobType === "string" ? savedSearch.jobType : "";
    if (localStorage.getItem(`${SEARCH_KEY}.lastRun`) !== localDateKey()) {
      searchJobs();
    } else {
      scheduleDailyRefresh();
    }
  }
} catch {
  showNotice("Could not restore the saved search from this browser.", true);
}
