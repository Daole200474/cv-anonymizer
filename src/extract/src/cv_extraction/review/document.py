"""Build a self-contained, offline visual review page for one extracted CV."""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

import pymupdf

if __package__:
    from ..pipeline.document import SectionClassifier
else:  # Allow the PowerShell wrapper to execute this file directly.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from cv_extraction.pipeline.document import SectionClassifier


SECTION_COLORS = {
    "header": "#64748b",
    "summary": "#8b5cf6",
    "education": "#0ea5e9",
    "skills": "#10b981",
    "experience": "#f97316",
    "projects": "#f59e0b",
    "certifications": "#ec4899",
    "awards": "#ef4444",
    "publications": "#43607e",
    "activities": "#14b8a6",
}


def _plain(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _flatten(value: Any, path: str = "") -> list[dict[str, Any]]:
    if isinstance(value, dict):
        result: list[dict[str, Any]] = []
        for key, child in value.items():
            result.extend(_flatten(child, f"{path}.{key}" if path else key))
        return result
    if isinstance(value, list):
        result = []
        for index, child in enumerate(value):
            result.extend(_flatten(child, f"{path}[{index}]"))
        return result
    return [{"path": path, "value": value}]


def _blocks(pdf_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    document = pymupdf.open(pdf_path)
    classifier = SectionClassifier(None)
    pages: list[dict[str, str]] = []
    blocks: list[dict[str, Any]] = []
    try:
        for page_number, page in enumerate(document, start=1):
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False)
            pages.append({
                "page": page_number,
                "width": page.rect.width,
                "height": page.rect.height,
                "image": "data:image/png;base64," + base64.b64encode(pixmap.tobytes("png")).decode("ascii"),
            })
            current_section = "header"
            for raw in page.get_text("blocks"):
                if len(raw) < 7 or raw[6] != 0 or not raw[4].strip():
                    continue
                text = " ".join(line.strip() for line in raw[4].splitlines() if line.strip())
                for line in raw[4].splitlines():
                    detected = classifier.classify(line.strip())
                    if detected:
                        current_section = detected
                        break
                blocks.append({
                    "id": f"p{page_number}b{len(blocks) + 1}",
                    "page": page_number,
                    "x": raw[0],
                    "y": raw[1],
                    "w": raw[2] - raw[0],
                    "h": raw[3] - raw[1],
                    "text": text,
                    "section": current_section,
                    "color": SECTION_COLORS.get(current_section, SECTION_COLORS["header"]),
                })
    finally:
        document.close()
    return pages, blocks


def _field_refs(payload: dict[str, Any], blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    refs: list[dict[str, Any]] = []
    for field in _flatten(payload):
        value = field["value"]
        text = str(value) if value is not None and not isinstance(value, bool) else ""
        needle = _plain(text)
        matching: list[str] = []
        if needle and needle not in {"not specified", "none", "null"}:
            for block in blocks:
                haystack = _plain(block["text"])
                if needle in haystack or (len(needle) >= 5 and needle in haystack):
                    matching.append(block["id"])
        refs.append({**field, "refs": matching[:5]})
    return refs


def _status(path: str, value: Any, uncertain: set[str]) -> str:
    if path in uncertain:
        return "uncertain"
    if value is None or value == "" or value == []:
        return "invalid"
    if ("date" in path or path.endswith("year")) and isinstance(value, str):
        if value.casefold() not in {"not specified", "present", "now"} and not re.search(r"\b(?:19|20)\d{2}\b", value):
            return "invalid"
    return "ok"


def _html(payload: dict[str, Any], pages: list[dict[str, str]], blocks: list[dict[str, Any]], output_name: str) -> str:
    uncertain = {item.get("field", "") for item in payload.get("uncertain_fields", [])}
    fields = []
    for field in _field_refs(payload, blocks):
        field["status"] = _status(field["path"], field["value"], uncertain)
        if field["status"] == "ok" and not field["refs"]:
            field["status"] = "unmapped"
        fields.append(field)
    block_status: dict[str, str] = {}
    for field in fields:
        for block_id in field["refs"]:
            previous = block_status.get(block_id)
            if field["status"] == "invalid" or previous == "invalid":
                block_status[block_id] = "invalid"
            elif field["status"] == "uncertain" or previous == "uncertain":
                block_status[block_id] = "uncertain"
            else:
                block_status[block_id] = "matched"
    for block in blocks:
        status = block_status.get(block["id"])
        block["reviewStatus"] = status or "unreviewed"
        block["reviewColor"] = {"invalid": "#991b1b", "uncertain": "#92400e", "matched": "#166534"}.get(status, block["color"])
    data = {"document": payload, "pages": pages, "blocks": blocks, "fields": fields, "outputName": output_name}
    data_json = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return r"""<!doctype html>
<html lang="vi"><meta charset="utf-8"><title>CV extraction review</title>
<style>
:root{font:14px system-ui,Segoe UI,sans-serif;color:#172033;background:#eef2f7}*{box-sizing:border-box}
body{margin:0}.top{position:sticky;top:0;z-index:4;background:#12233f;color:#fff;padding:12px 18px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}.top h1{font-size:17px;margin:0 18px 0 0}.top button{border:0;border-radius:7px;padding:8px 12px;cursor:pointer;font-weight:650}.save{background:#39c27f}.download{background:#80bfff}.layout{display:block;padding:14px;max-width:1120px;margin:auto}.panel{background:#fff;border:1px solid #d9e0ea;border-radius:10px;box-shadow:0 3px 14px #15233a12;overflow:auto}.field-panel{display:none;margin-top:14px}.field-panel.open{display:block}.pages{padding:60px 14px 14px}.page{position:relative;margin:0 auto 18px;max-width:1000px;box-shadow:0 2px 12px #15233a2b;background:#fff}.page img{display:block;width:100%}.box{position:absolute;border:2px solid;border-radius:4px;background:#ffffff18;cursor:pointer;transition:.15s}.box:hover,.box.active{z-index:2;background:#fff8;border-width:4px;box-shadow:0 0 0 3px #fff,0 0 16px #17203388}.legend{position:fixed;top:0;left:0;right:0;z-index:10;display:flex;gap:10px;flex-wrap:wrap;padding:10px 24px;background:#fff;border-bottom:1px solid #e4e9f0;box-shadow:0 2px 8px #17203318}.legend span{font-size:12px}.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:3px}.fields{padding:12px}.field{border:1px solid #dfe5ed;border-left:6px solid #94a3b8;border-radius:7px;padding:9px;margin-bottom:8px;background:#fff}.field.ok{border-left-color:#22a06b}.field.uncertain{border-left-color:#eab308;background:#fffbea}.field.invalid{border-left-color:#dc3545;background:#fff5f5}.path{font:12px ui-monospace,monospace;color:#516078;margin-bottom:5px}.field textarea,.field input{width:100%;font:13px ui-monospace,monospace;border:1px solid #cbd5e1;border-radius:5px;padding:6px}.actions{display:flex;gap:6px;margin-top:7px}.actions button{border:1px solid #cbd5e1;background:#f8fafc;border-radius:5px;padding:4px 8px;cursor:pointer}.actions .yes{color:#087443}.actions .no{color:#b42318}.note{color:#61708a;font-size:12px;padding:0 14px 10px}.empty{padding:40px;text-align:center;color:#64748b}@media(max-width:900px){.layout{padding:8px}.pages{padding-top:60px}}
</style><body><main class="layout"><section class="panel"><div class="legend" id="legend"></div><div class="pages" id="pages"></div></section><section id="fieldPanel" class="panel field-panel"><div class="note">Bấm field để làm sáng khung nguồn bên trái. Vàng = uncertain, đỏ = thiếu/sai định dạng. Có thể sửa trực tiếp.</div><div class="fields" id="fields"></div></section></main>
<script>
const DATA=__DATA__;
const colors={header:'#64748b',summary:'#8b5cf6',education:'#0ea5e9',skills:'#10b981',experience:'#f97316',projects:'#f59e0b',certifications:'#ec4899',awards:'#ef4444',publications:'#43607e',activities:'#14b8a6'};
let selected=null;
document.getElementById('legend').innerHTML=Object.entries(colors).map(([k,v])=>`<span><i class="dot" style="background:${v}"></i>${k}</span>`).join('')+'<span><i class="dot" style="background:#166534"></i>khớp nguồn</span><span><i class="dot" style="background:#92400e"></i>uncertain</span><span><i class="dot" style="background:#991b1b"></i>sai/thiếu</span><span><i class="dot" style="background:#64748b"></i>chưa đối chiếu</span>';
const blocksById=Object.fromEntries(DATA.blocks.map(b=>[b.id,b]));
function renderPages(){document.getElementById('pages').innerHTML=DATA.pages.map(p=>{const boxes=DATA.blocks.filter(b=>b.page===p.page).map(b=>`<div id="box-${b.id}" class="box" title="${esc(b.text)}" style="left:${b.x/p.width*100}%;top:${b.y/p.height*100}%;width:${b.w/p.width*100}%;height:${b.h/p.height*100}%;border-color:${b.reviewColor||b.color}" onclick="selectBlock('${b.id}')"></div>`).join('');return `<div class="page"><img src="${p.image}" alt="Trang ${p.page}">${boxes}</div>`}).join('')||'<div class="empty">Không có ảnh trang</div>'}
function toggleFields(){document.getElementById('fieldPanel').classList.toggle('open')}
function renderFields(){document.getElementById('fields').innerHTML=DATA.fields.map((f,i)=>`<article id="field-${i}" class="field ${f.status}" onclick="selectField(${i})"><div class="path">${esc(f.path)} · ${f.status}</div><textarea rows="${typeof f.value==='object'?4:2}" onchange="editField(${i},this.value)">${esc(typeof f.value==='object'?JSON.stringify(f.value):String(f.value??''))}</textarea><div class="actions"><button class="yes" onclick="mark(event,${i},'ok')">Đúng</button><button class="no" onclick="mark(event,${i},'invalid')">Sai</button><button onclick="mark(event,${i},'uncertain')">Uncertain</button></div></article>`).join('')}
function selectField(i){selected=i;document.querySelectorAll('.field').forEach(x=>x.classList.remove('active'));document.getElementById('field-'+i).classList.add('active');document.querySelectorAll('.box').forEach(x=>x.classList.remove('active'));(DATA.fields[i].refs||[]).forEach(id=>document.getElementById('box-'+id)?.classList.add('active'));document.getElementById('box-'+(DATA.fields[i].refs||[])[0])?.scrollIntoView({behavior:'smooth',block:'center'})}
function selectBlock(id){document.querySelectorAll('.box').forEach(x=>x.classList.remove('active'));document.getElementById('box-'+id)?.classList.add('active');const i=DATA.fields.findIndex(f=>(f.refs||[]).includes(id));if(i>=0)document.getElementById('field-'+i)?.scrollIntoView({behavior:'smooth',block:'center'})}
function editField(i,value){try{DATA.fields[i].value=typeof DATA.fields[i].value==='object'?JSON.parse(value):value}catch{DATA.fields[i].value=value}DATA.fields[i].status='ok';renderFields()}
function mark(e,i,status){e.stopPropagation();DATA.fields[i].status=status;renderFields();selectField(i)}
function setPath(root,path,value){const parts=path.match(/[^.\[\]]+|\[(\d+)\]/g);let cur=root;parts.slice(0,-1).forEach(p=>cur= /^\d+$/.test(p)?cur[Number(p)]:cur[p]);const last=parts[parts.length-1];if(/^\d+$/.test(last))cur[Number(last)]=value;else cur[last]=value}
function materialize(){DATA.fields.forEach(f=>setPath(DATA.document,f.path,f.value));return DATA.document}
function saveGroundTruth(){const value=materialize();value.extraction_review={reviewed_at:new Date().toISOString(),statuses:Object.fromEntries(DATA.fields.map(f=>[f.path,f.status]))};localStorage.setItem('cv-review-'+(value.document_id||'document'),JSON.stringify(value));download('ground-truth-'+(value.document_id||'document')+'.json',JSON.stringify(value,null,2))}
function downloadJson(){download((DATA.document.document_id||'extraction')+'.json',JSON.stringify(materialize(),null,2))}
function download(name,text){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'application/json'}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
renderPages();renderFields();
</script></body></html>""".replace("__DATA__", data_json)


def build_review(pdf_path: Path, json_path: Path, output: Path) -> Path:
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    pages, blocks = _blocks(pdf_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(_html(payload, pages, blocks, output.name), encoding="utf-8")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Build an offline visual extraction review page")
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or args.json.with_suffix(".review.html")
    build_review(args.pdf.resolve(), args.json.resolve(), output.resolve())
    print(f"review={output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
