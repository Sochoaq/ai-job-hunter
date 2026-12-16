import re
import sys
import json
import html
import requests
from typing import List, Dict, Any

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

TRACK_PATTERNS = {
    "AI_ENGINEERING": [
        r"\b(ai|artificial intelligence)\b",
        r"\b(machine learning|deep learning)\b",
        r"\b(computer vision|opencv|yolo)\b",
        r"\b(pytorch|tensorflow|scikit-learn)\b",
        r"\b(mlops|llm|nlp|data science)\b"
    ],
    "CLOUD_DEVOPS": [
        r"\b(cloud engineer|cloud architect)\b",
        r"\b(devops|devsecops|sre)\b",
        r"\b(aws|amazon web services)\b",
        r"\b(docker|kubernetes|k8s)\b",
        r"\b(ci/cd|github actions|gitlab ci)\b",
        r"\b(backend developer|backend engineer)\b",
        r"\b(python developer|python engineer)\b",
        r"\b(linux sysadmin|infrastructure)\b",
        r"\b(ciberseguridad|cybersecurity|security engineer)\b"
    ],
    "HARDWARE_EMBEDDED": [
        r"\b(embedded systems?|embedded software|firmware)\b",
        r"\b(microcontroller|esp32|stm32|arm cortex)\b",
        r"\b(iot|internet of things|telemetry)\b",
        r"\b(hardware engineer|circuit design|pcb)\b",
        r"\b(c\+\+ developer|c/c\+\+)\b",
        r"\b(fpga|verilog|vhdl)\b",
        r"\b(plc|automatizaci[oó]n|scada|control industrial)\b",
        r"\b(instrumentaci[oó]n|field engineer|ingeniero de proyectos)\b"
    ]
}

DISQUALIFYING_PATTERNS = [
    r"\b(german|deutsch|fließend deutsch|deutschkenntnisse)\b",
    r"\b(french|français)\b",
    r"\b(c1|c2|native english only|native english speaker mandatory)\b"
]

def clean_html(raw_html: str) -> str:
    """Elimina etiquetas HTML de la descripción de la vacante."""
    if not raw_html:
        return ""
    clean = re.sub(r"<[^>]+>", " ", raw_html)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean

def is_disqualified(text: str) -> bool:
    text_lower = text.lower()
    for pat in DISQUALIFYING_PATTERNS:
        if re.search(pat, text_lower):
            return True
    return False

def detect_track(title: str, tags: List[str], desc: str) -> str:
    """Determina qué track coincide con mayor peso en el título y tags."""
    weighted_text = f"{title} {title} {' '.join(tags)} {' '.join(tags)} {desc[:400]}".lower()
    scores = {track: 0 for track in TRACK_PATTERNS}
    for track, patterns in TRACK_PATTERNS.items():
        for pat in patterns:
            matches = len(re.findall(pat, weighted_text))
            scores[track] += matches
    best_track = max(scores, key=scores.get)
    if scores[best_track] > 0:
        return best_track
    return "HARDWARE_EMBEDDED" if any(w in weighted_text for w in ["proyecto", "automatizacion", "control"]) else "AI_ENGINEERING"

def scout_linkedin_jobs(query: str, location: str = "Bogota, Colombia", limit: int = 10, recent_week: bool = True) -> List[Dict[str, Any]]:
    """Consulta la API pública guest de LinkedIn para Colombia/Bogotá (por defecto últimos 7 días)."""
    jobs = []
    try:
        tpr = "&f_TPR=r604800" if recent_week else ""
        url = f"https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords={query.replace(' ', '+')}&location={location.replace(' ', '+')}{tpr}&start=0"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "es-ES,es;q=0.9,en;q=0.8"
        }
        res = requests.get(url, headers=headers, timeout=12)
        if res.status_code == 200:
            titles = re.findall(r'<h3[^>]*base-search-card__title[^>]*>(.*?)</h3>', res.text, re.DOTALL)
            companies = re.findall(r'<h4[^>]*base-search-card__subtitle[^>]*>(.*?)</h4>', res.text, re.DOTALL)
            links = re.findall(r'<a[^>]*class="base-card__full-link[^"]*"[^>]*href="([^"]+)"', res.text)
            locs = re.findall(r'<span[^>]*class="job-search-card__location"[^>]*>(.*?)</span>', res.text, re.DOTALL)

            for i in range(min(len(titles), len(companies))):
                t = clean_html(titles[i])
                c = clean_html(companies[i])
                l = links[i].split("?")[0] if i < len(links) else ""
                loc = clean_html(locs[i]) if i < len(locs) else location

                # Extraer Job ID de LinkedIn para posible detalle
                job_id_match = re.search(r'-(\d+)$', l)
                job_id = job_id_match.group(1) if job_id_match else ""

                track = detect_track(t, [c], "")
                jobs.append({
                    "source": "LinkedIn (Multinacional)",
                    "title": t,
                    "company": c,
                    "url": l,
                    "job_id": job_id,
                    "location": loc,
                    "track_hint": track,
                    "description": f"Vacante de {t} en la multinacional {c} ({loc}). Enlace de postulación directa: {l}"
                })
                if len(jobs) >= limit:
                    break
    except Exception as e:
        print(f"[!] Error consultando LinkedIn para '{query}': {e}")
    return jobs

def fetch_linkedin_job_detail(job_id: str) -> str:
    """Obtiene la descripción completa de una vacante de LinkedIn."""
    if not job_id:
        return ""
    try:
        url = f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            return clean_html(res.text)
    except Exception:
        pass
    return ""

def scout_multinationals(location: str = "Bogota, Colombia", limit_per_cluster: int = 5) -> List[Dict[str, Any]]:
    """
    Busca vacantes en multinacionales líderes en Colombia y Latinoamérica
    alineadas con los 3 perfiles técnicos de Santiago.
    """
    print(f"[*] Rastreador de Multinacionales activo para: {location}...")
    clusters = [
        "Bancolombia OR BBVA OR NTT DATA OR Deloitte Inteligencia Artificial OR Agentes IA OR Machine Learning OR Talento B",
        "Siemens OR Schneider OR ABB OR GEA OR Tetra Pak",
        "Mastercard OR Unisys OR Inetum OR IBM OR Cisco Ciberseguridad",
        "Mercado Libre OR Globant OR Oracle Cloud",
        "Ingeniero de Proyectos Industriales CAPEX Automatizacion",
        "Quala OR Bavaria OR CasaLuker Proyectos"
    ]

    all_jobs = []
    seen_urls = set()

    for q in clusters:
        cluster_jobs = scout_linkedin_jobs(q, location=location, limit=limit_per_cluster)
        for j in cluster_jobs:
            if j["url"] and j["url"] not in seen_urls:
                seen_urls.add(j["url"])
                all_jobs.append(j)

    print(f"[OK] Se encontraron {len(all_jobs)} ofertas vigentes de multinacionales.")
    return all_jobs

def scout_bancolombia(queries: List[str] = None) -> List[Dict[str, Any]]:
    """
    Rastrea ofertas de empleo abiertas directamente en el portal oficial de Grupo Bancolombia
    (SuccessFactors) y filtra por roles de Inteligencia Artificial, Analítica, Software y Talento B.
    """
    if queries is None:
        queries = ["talento b", "inteligencia artificial", "modelos", "analitico", "software", "datos"]
    
    base_url = "https://empleo.grupobancolombia.com"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    jobs = []
    seen = set()

    for q in queries:
        url = f"{base_url}/bancolombia/search/?q={q.replace(' ', '+')}&locationsearch=Colombia"
        try:
            r = requests.get(url, headers=headers, timeout=10)
            if r.status_code == 200:
                matches = re.findall(r'href=["\'](/bancolombia/job/[^"\']+)["\'][^>]*>(.*?)</a>', r.text)
                for path, title_raw in matches:
                    clean_title = clean_html(title_raw)
                    clean_path = path.split('?')[0]
                    full_url = f"{base_url}{clean_path}"
                    if clean_title and full_url not in seen:
                        seen.add(full_url)
                        track = detect_track(clean_title, ["Bancolombia"], "")
                        jobs.append({
                            "source": "Grupo Bancolombia (Portal Oficial)",
                            "title": clean_title,
                            "company": "Bancolombia",
                            "url": full_url,
                            "location": "Colombia",
                            "track_hint": track,
                            "description": f"Vacante de {clean_title} en Grupo Bancolombia. Postulación directa: {full_url}"
                        })
        except Exception as e:
            print(f"[!] Error al rastrear Bancolombia para '{q}': {e}")
    return jobs

def scout_remoteok(limit: int = 30) -> List[Dict[str, Any]]:
    """Obtiene vacantes tecnológicas remotas desde RemoteOK."""
    jobs = []
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        res = requests.get("https://remoteok.com/api", headers=headers, timeout=10)
        if res.status_code == 200:
            data = res.json()
            for item in data:
                if not isinstance(item, dict) or "position" not in item:
                    continue
                title = item.get("position", "")
                company = item.get("company", "")
                tags = item.get("tags", [])
                desc = clean_html(item.get("description", ""))
                url = item.get("url") or item.get("apply_url") or f"https://remoteok.com/l/{item.get('id', '')}"
                location = item.get("location", "Remote")

                combined = f"{title} {' '.join(tags)} {desc}"
                if is_disqualified(combined):
                    continue

                track = detect_track(title, tags, desc)
                if track:
                    jobs.append({
                        "source": "RemoteOK",
                        "title": title,
                        "company": company,
                        "url": url,
                        "location": location,
                        "tags": tags,
                        "track_hint": track,
                        "description": desc
                    })
                if len(jobs) >= limit:
                    break
    except Exception as e:
        print(f"[!] Error explorando RemoteOK: {e}")
    return jobs

def scout_arbeitnow(limit: int = 30) -> List[Dict[str, Any]]:
    """Obtiene vacantes tecnológicas remotas desde Arbeitnow."""
    jobs = []
    try:
        res = requests.get("https://www.arbeitnow.com/api/job-board-api", timeout=10)
        if res.status_code == 200:
            items = res.json().get("data", [])
            for item in items:
                title = item.get("title", "")
                company = item.get("company_name", "")
                tags = item.get("tags", [])
                desc = clean_html(item.get("description", ""))
                url = item.get("url", "")
                location = item.get("location", "Remote")
                is_remote = item.get("remote", False)

                if not is_remote:
                    continue

                combined = f"{title} {' '.join(tags)} {desc}"
                if is_disqualified(combined):
                    continue

                track = detect_track(title, tags, desc)
                if track:
                    jobs.append({
                        "source": "Arbeitnow",
                        "title": title,
                        "company": company,
                        "url": url,
                        "location": location,
                        "tags": tags,
                        "track_hint": track,
                        "description": desc
                    })
                if len(jobs) >= limit:
                    break
    except Exception as e:
        print(f"[!] Error explorando Arbeitnow: {e}")
    return jobs

def scout_elempleo(queries: List[str] = None, limit_per_query: int = 6) -> List[Dict[str, Any]]:
    """Consulta ofertas de empleo en el portal líder de Colombia ElEmpleo.com."""
    if queries is None:
        queries = ["inteligencia artificial", "machine learning", "ingeniero datos"]
    
    jobs = []
    seen = set()
    base_url = "https://www.elempleo.com"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    for q in queries:
        try:
            url = f"{base_url}/co/ofertas-empleo?trabajo={q.replace(' ', '+')}"
            res = requests.get(url, headers=headers, timeout=10)
            if res.status_code == 200:
                matches = re.findall(r'<a[^>]*href="(/co/ofertas-trabajo/[^"]+)"[^>]*title="([^"]+)"', res.text)
                count = 0
                for path, title_raw in matches:
                    clean_path = path.split('?')[0]
                    full_url = f"{base_url}{clean_path}"
                    clean_title = html.unescape(title_raw).strip()
                    if full_url not in seen and clean_title:
                        seen.add(full_url)
                        track = detect_track(clean_title, ["ElEmpleo"], "")
                        jobs.append({
                            "source": "ElEmpleo.com",
                            "title": clean_title,
                            "company": "Empresa Líder (ElEmpleo)",
                            "url": full_url,
                            "location": "Colombia",
                            "track_hint": track,
                            "description": f"Vacante de {clean_title} publicada en ElEmpleo.com Colombia. Enlace: {full_url}"
                        })
                        count += 1
                        if count >= limit_per_query:
                            break
        except Exception as e:
            print(f"[!] Error consultando ElEmpleo para '{q}': {e}")
    return jobs

def scout_computrabajo(queries: List[str] = None, limit_per_query: int = 6) -> List[Dict[str, Any]]:
    """Consulta ofertas de empleo en Computrabajo Colombia."""
    if queries is None:
        queries = ["inteligencia artificial", "machine learning"]

    jobs = []
    seen = set()
    base_url = "https://co.computrabajo.com"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    for q in queries:
        try:
            url = f"{base_url}/empleos-en-colombia?q={q.replace(' ', '+')}"
            res = requests.get(url, headers=headers, timeout=10)
            if res.status_code == 200:
                matches = re.findall(r'href="(/ofertas-de-trabajo/[^"]+)"[^>]*>([^<]+)</a>', res.text)
                count = 0
                for path, title_raw in matches:
                    clean_path = path.split('#')[0]
                    full_url = f"{base_url}{clean_path}"
                    clean_title = html.unescape(title_raw).strip()
                    if full_url not in seen and clean_title and len(clean_title) > 3:
                        seen.add(full_url)
                        track = detect_track(clean_title, ["Computrabajo"], "")
                        jobs.append({
                            "source": "Computrabajo",
                            "title": clean_title,
                            "company": "Empresa en Computrabajo",
                            "url": full_url,
                            "location": "Colombia",
                            "track_hint": track,
                            "description": f"Vacante de {clean_title} en Computrabajo Colombia. Enlace: {full_url}"
                        })
                        count += 1
                        if count >= limit_per_query:
                            break
        except Exception as e:
            print(f"[!] Error consultando Computrabajo para '{q}': {e}")
    return jobs

def scout_getonbrd(categories: List[str] = None, limit_per_category: int = 8) -> List[Dict[str, Any]]:
    """Consulta Get on Board (bolsa de empleo tech de LatAm con soporte remoto y Colombia)."""
    if categories is None:
        categories = ["machine-learning-ai", "data-science-analytics", "sysadmin-devops-qa"]

    jobs = []
    seen = set()
    for cat in categories:
        try:
            url = f"https://www.getonbrd.com/api/v0/categories/{cat}/jobs?expand[]=company"
            res = requests.get(url, timeout=10)
            if res.status_code == 200:
                data = res.json().get("data", [])
                count = 0
                for item in data:
                    attr = item.get("attributes", {})
                    title = attr.get("title", "")
                    company_data = attr.get("company", {}).get("data", {}).get("attributes", {})
                    company = company_data.get("name", "Tech Company")
                    countries = attr.get("countries", [])
                    is_remote = attr.get("remote", False)
                    desc = clean_html(attr.get("description", ""))
                    slug_id = item.get("id", "")
                    url_job = f"https://www.getonbrd.com/jobs/{slug_id}"

                    loc_str = "Remoto (LatAm)" if is_remote else (", ".join(countries) if countries else "LatAm")
                    if url_job not in seen and not is_disqualified(f"{title} {desc}"):
                        seen.add(url_job)
                        track = detect_track(title, [company], desc)
                        jobs.append({
                            "source": "Get on Board",
                            "title": title,
                            "company": company,
                            "url": url_job,
                            "location": loc_str,
                            "track_hint": track,
                            "description": f"{title} en {company} ({loc_str}). {desc[:400]}"
                        })
                        count += 1
                        if count >= limit_per_category:
                            break
        except Exception as e:
            print(f"[!] Error consultando Get on Board para '{cat}': {e}")
    return jobs

def scout_himalayas(limit: int = 20) -> List[Dict[str, Any]]:
    """Obtiene vacantes remotas desde la API pública de Himalayas."""
    jobs = []
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        res = requests.get(f"https://himalayas.app/jobs/api?limit={max(limit, 30)}", headers=headers, timeout=12)
        if res.status_code == 200:
            for item in res.json().get("jobs", []):
                title = item.get("title", "")
                company = item.get("companyName", "Tech Company")
                tags = item.get("categories") or []
                desc = clean_html(item.get("excerpt") or item.get("description", ""))
                url = item.get("applicationLink") or item.get("guid") or ""
                locs = item.get("locationRestrictions") or []
                location = ", ".join(locs) if locs else "Remote"

                if not title or not url:
                    continue
                if is_disqualified(f"{title} {' '.join(tags)} {desc}"):
                    continue

                track = detect_track(title, tags, desc)
                jobs.append({
                    "source": "Himalayas",
                    "title": title,
                    "company": company,
                    "url": url,
                    "location": location,
                    "tags": tags,
                    "track_hint": track,
                    "description": desc[:600]
                })
                if len(jobs) >= limit:
                    break
    except Exception as e:
        print(f"[!] Error explorando Himalayas: {e}")
    return jobs

def scout_vacantes_lat(limit: int = 20) -> List[Dict[str, Any]]:
    """Obtiene vacantes remotas en USD para LatAm desde vacantes.lat."""
    jobs = []
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        res = requests.get("https://vacantes.lat/api/jobs", headers=headers, timeout=12)
        if res.status_code == 200:
            for item in res.json().get("jobs", []):
                title = item.get("title", "")
                company = item.get("company", "Empresa LatAm")
                tags = item.get("tags") or []
                desc = clean_html(item.get("description", ""))
                detail_path = item.get("detailPath") or f"/vacante/{item.get('id', '')}"
                url = detail_path if detail_path.startswith("http") else f"https://vacantes.lat{detail_path}"
                location = item.get("location") or item.get("primaryLocation") or "Remoto (LatAm)"

                if not title:
                    continue
                if is_disqualified(f"{title} {' '.join(tags)} {desc}"):
                    continue

                track = detect_track(title, tags, desc)
                jobs.append({
                    "source": "vacantes.lat",
                    "title": title,
                    "company": company,
                    "url": url,
                    "location": location,
                    "tags": tags,
                    "track_hint": track,
                    "description": desc[:600]
                })
                if len(jobs) >= limit:
                    break
    except Exception as e:
        print(f"[!] Error explorando vacantes.lat: {e}")
    return jobs

def scout_workana(queries: List[str] = None, limit_per_query: int = 6) -> List[Dict[str, Any]]:
    """Consulta proyectos freelance tech/IA en Workana."""
    if queries is None:
        queries = ["python", "inteligencia artificial", "automatizacion"]

    jobs = []
    seen = set()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    for q in queries:
        try:
            url = f"https://www.workana.com/jobs?language=es&query={q.replace(' ', '+')}"
            res = requests.get(url, headers=headers, timeout=12)
            if res.status_code != 200:
                continue
            m = re.search(r":results-initials='([^']+)'", res.text)
            if not m:
                continue
            data = json.loads(html.unescape(m.group(1)))
            count = 0
            for item in data.get("results", []):
                title = clean_html(item.get("title", ""))
                slug = item.get("slug", "")
                job_url = item.get("url") or (f"https://www.workana.com/job/{slug}" if slug else "")
                if job_url and not job_url.startswith("http"):
                    job_url = f"https://www.workana.com{job_url}"
                if not title or not job_url or job_url in seen:
                    continue

                desc = clean_html(item.get("description", ""))
                if is_disqualified(f"{title} {desc}"):
                    continue

                seen.add(job_url)
                budget = item.get("budget", "")
                company = item.get("authorName") or "Cliente Workana"
                skills = [s.get("anchorText", "") for s in (item.get("skills") or []) if isinstance(s, dict)]
                track = detect_track(title, skills, desc)
                jobs.append({
                    "source": "Workana",
                    "title": title,
                    "company": company,
                    "url": job_url,
                    "location": f"Remoto / Freelance ({budget})" if budget else "Remoto / Freelance",
                    "tags": skills,
                    "track_hint": track,
                    "description": desc[:600]
                })
                count += 1
                if count >= limit_per_query:
                    break
        except Exception as e:
            print(f"[!] Error explorando Workana para '{q}': {e}")
    return jobs

def scout_wellfound(limit: int = 15) -> List[Dict[str, Any]]:
    """Obtiene vacantes de startups desde Wellfound."""
    jobs = []
    seen = set()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9"
    }
    try:
        res = requests.get("https://wellfound.com/jobs", headers=headers, timeout=12)
        if res.status_code == 200:
            matches = re.findall(r'<a[^>]*href="(/jobs/\d+-[^"]+)"[^>]*>(.*?)</a>', res.text, re.DOTALL)
            for path, raw_title in matches:
                title = html.unescape(clean_html(raw_title))
                full_url = f"https://wellfound.com{path.split('?')[0]}"
                if not title or full_url in seen or is_disqualified(title):
                    continue
                seen.add(full_url)
                track = detect_track(title, ["Wellfound"], "")
                jobs.append({
                    "source": "Wellfound",
                    "title": title,
                    "company": "Startup (Wellfound)",
                    "url": full_url,
                    "location": "Startup / Remote",
                    "track_hint": track,
                    "description": f"Vacante de {title} en Wellfound. Enlace directo: {full_url}"
                })
                if len(jobs) >= limit:
                    break
    except Exception as e:
        print(f"[!] Error explorando Wellfound: {e}")
    return jobs

def scout_teal(limit: int = 15) -> List[Dict[str, Any]]:
    """Obtiene vacantes públicas desde Teal Job Board."""
    jobs = []
    seen = set()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    try:
        res = requests.get("https://www.tealhq.com/jobs", headers=headers, timeout=12)
        if res.status_code == 200:
            matches = re.findall(r'<a[^>]*href="(/job/[^"]+)"[^>]*>(.*?)</a>', res.text, re.DOTALL)
            for path, raw_text in matches:
                full_url = f"https://www.tealhq.com{path.split('?')[0]}"
                slug_title = path.split("/job/")[-1].split("_")[0].replace("-", " ").title()
                title = html.unescape(clean_html(raw_text)) or slug_title
                if not title or full_url in seen or is_disqualified(title):
                    continue
                seen.add(full_url)
                track = detect_track(title, ["Teal"], "")
                jobs.append({
                    "source": "Teal",
                    "title": title,
                    "company": "Empresa en Teal",
                    "url": full_url,
                    "location": "Remote / Global",
                    "track_hint": track,
                    "description": f"Vacante de {title} en Teal. Enlace: {full_url}"
                })
                if len(jobs) >= limit:
                    break
    except Exception as e:
        print(f"[!] Error explorando Teal: {e}")
    return jobs

def scout_tecnoempleo(queries: List[str] = None, limit_per_query: int = 5) -> List[Dict[str, Any]]:
    """Consulta ofertas tech en Tecnoempleo (maneja bloqueo anti-bot con gracia)."""
    if queries is None:
        queries = ["inteligencia artificial", "python"]
    jobs = []
    seen = set()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "es-ES,es;q=0.9"
    }
    for q in queries:
        try:
            url = f"https://www.tecnoempleo.com/ofertas-trabajo/?te={q.replace(' ', '+')}"
            res = requests.get(url, headers=headers, timeout=10)
            if res.status_code == 200:
                matches = re.findall(r'<a[^>]*href="(https://www\.tecnoempleo\.com/[^"]+/rf-[^"]+)"[^>]*>(.*?)</a>', res.text, re.DOTALL)
                count = 0
                for job_url, raw_title in matches:
                    clean_title = html.unescape(clean_html(raw_title))
                    if job_url not in seen and clean_title:
                        seen.add(job_url)
                        track = detect_track(clean_title, ["Tecnoempleo"], "")
                        jobs.append({
                            "source": "Tecnoempleo",
                            "title": clean_title,
                            "company": "Empresa Tech (Tecnoempleo)",
                            "url": job_url,
                            "location": "España / Remoto",
                            "track_hint": track,
                            "description": f"Vacante de {clean_title} en Tecnoempleo. Enlace: {job_url}"
                        })
                        count += 1
                        if count >= limit_per_query:
                            break
        except Exception:
            pass
    return jobs

def scout_malt(queries: List[str] = None, limit_per_query: int = 5) -> List[Dict[str, Any]]:
    """Consulta proyectos freelance en Malt (maneja bloqueo anti-bot con gracia)."""
    if queries is None:
        queries = ["python", "ai"]
    jobs = []
    seen = set()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "es-ES,es;q=0.9"
    }
    for q in queries:
        try:
            url = f"https://www.malt.es/s?q={q.replace(' ', '+')}"
            res = requests.get(url, headers=headers, timeout=10)
            if res.status_code == 200:
                matches = re.findall(r'<a[^>]*href="(/projects/[^"]+)"[^>]*>(.*?)</a>', res.text, re.DOTALL)
                count = 0
                for path, raw_title in matches:
                    full_url = f"https://www.malt.es{path.split('?')[0]}"
                    clean_title = html.unescape(clean_html(raw_title))
                    if full_url not in seen and clean_title:
                        seen.add(full_url)
                        track = detect_track(clean_title, ["Malt"], "")
                        jobs.append({
                            "source": "Malt",
                            "title": clean_title,
                            "company": "Cliente Malt",
                            "url": full_url,
                            "location": "Freelance / Remoto",
                            "track_hint": track,
                            "description": f"Proyecto {clean_title} en Malt. Enlace: {full_url}"
                        })
                        count += 1
                        if count >= limit_per_query:
                            break
        except Exception:
            pass
    return jobs

def scout_tellmejobs(limit: int = 10) -> List[Dict[str, Any]]:
    """Consulta TellMeJobs si expone listado o feed público."""
    jobs = []
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    for endpoint in ["https://tellmejobs.com/api/jobs", "https://tellmejobs.com/jobs"]:
        try:
            res = requests.get(endpoint, headers=headers, timeout=8)
            if res.status_code == 200 and "application/json" in res.headers.get("content-type", ""):
                for item in res.json()[:limit]:
                    title = item.get("title", "")
                    url = item.get("url", "")
                    if title and url:
                        jobs.append({
                            "source": "TellMeJobs",
                            "title": title,
                            "company": item.get("company", "TellMeJobs"),
                            "url": url,
                            "location": item.get("location", "Remote"),
                            "track_hint": detect_track(title, [], item.get("description", "")),
                            "description": clean_html(item.get("description", ""))[:600]
                        })
                break
        except Exception:
            pass
    return jobs

def find_jobs(max_results: int = 25) -> List[Dict[str, Any]]:
    """Explora bolsas de empleo remotas, freelance y regionales como fuentes básicas."""
    print("[*] Explorando ofertas en Get on Board, RemoteOK, Arbeitnow, Himalayas, vacantes.lat, Workana, Wellfound, Teal, Tecnoempleo, Malt y TellMeJobs...")
    all_jobs = []
    per_board = max(3, max_results // 6)
    all_jobs.extend(scout_getonbrd(limit_per_category=4))
    all_jobs.extend(scout_remoteok(limit=per_board))
    all_jobs.extend(scout_arbeitnow(limit=per_board))
    all_jobs.extend(scout_himalayas(limit=per_board))
    all_jobs.extend(scout_vacantes_lat(limit=per_board))
    all_jobs.extend(scout_workana(limit_per_query=max(2, per_board // 2)))
    all_jobs.extend(scout_wellfound(limit=per_board))
    all_jobs.extend(scout_teal(limit=per_board))
    all_jobs.extend(scout_tecnoempleo(limit_per_query=3))
    all_jobs.extend(scout_malt(limit_per_query=3))
    all_jobs.extend(scout_tellmejobs(limit=per_board))
    print(f"[OK] Se encontraron {len(all_jobs)} ofertas potenciales alineadas a tus tracks.")
    return all_jobs

if __name__ == "__main__":
    results = scout_multinationals(limit_per_cluster=2)
    for i, j in enumerate(results, 1):
        print(f"{i}. [{j['track_hint']}] {j['title']} @ {j['company']} ({j['location']})")
