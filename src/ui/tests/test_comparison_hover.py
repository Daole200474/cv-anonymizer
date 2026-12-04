"""Recorded proof links and the actual two-way browser interaction, synthetic only."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from src.ui.comparison import comparison_links
from test_shared_comparison import comparison_client  # noqa: F401


def test_only_matched_rows_with_ids_and_proof_paths_create_links():
    assert comparison_links({"requirement_results": None}) == []
    result = comparison_links({"requirement_results": [None,
        {"id": "missing", "status": "not_evidenced", "evidence": [{"path": "skills.tools[0]"}]},
        {"id": "failed", "status": "not_matched", "evidence": [{"path": "skills.tools[0]"}]},
        {"status": "matched", "evidence": [{"path": "skills.tools[0]"}]},
        {"id": "no-proof", "status": "matched", "evidence": None},
        {"id": "sql", "criterion": "skills", "status": "matched", "evidence": [
            None, {"path": " "}, {"path": "skills.tools[0]"}, {"path": " skills.tools[0] "},
            {"path": "work_experience[0].responsibilities[4]", "value": "DO_NOT_EMBED_VALUE"}]}]})
    assert result == [{"id": "sql", "criterion": "skills",
                       "paths": ["skills.tools[0]", "work_experience[0].responsibilities[4]"]}]
    assert "DO_NOT_EMBED_VALUE" not in json.dumps(result)


def test_both_views_expose_the_same_recorded_hover_links(comparison_client):  # noqa: F811 - imported pytest fixture
    client, _, _ = comparison_client
    recruiter = client.get("/candidates/shared-view")
    candidate = client.get("/applications/shared-view/comparison?token=own-token")
    assert recruiter.context["comparison_links"] == candidate.context["comparison_links"]
    assert candidate.context["comparison_links"][0]["paths"] == ["work_experience[0].responsibilities[4]"]
    for page in (candidate, recruiter):
        assert "data-comparison-links=" in page.text
        assert 'data-evidence-path="work_experience[0]"' in page.text
        assert 'data-evidence-path="certifications[0]"' in page.text


@pytest.mark.skipif(not shutil.which("node"), reason="Node required for actual interaction JavaScript")
def test_bidirectional_hover_focus_clear_and_no_transitive_expansion():
    script = r"""
const fs=require('fs'),vm=require('vm');
const source=fs.readFileSync(process.argv[1],'utf8');
const start=source.indexOf('function initializeComparisonHover(root)');
const end=source.indexOf("document.querySelectorAll('[data-comparison-links]')",start);
function node(path,id){
 const classes=new Set();
 return {dataset:{evidencePath:path,reqId:id},parentElement:null,
  classList:{add:x=>classes.add(x),remove:x=>classes.delete(x),contains:x=>classes.has(x)},classes};
}
const job=node('work_experience[0]'), sql=node('work_experience[0].responsibilities[4]');
const certificate=node('certifications[0]'), english=node('skills.languages[0]');
const jd1=node(null,'sql'), jd2=node(null,'english'), missing=node(null,'missing');
const events={};
const root={dataset:{comparisonLinks:JSON.stringify([
 {id:'sql',paths:['work_experience[0].responsibilities[4]']},
 {id:'english',paths:['certifications[0].name','work_experience[0].responsibilities[4]']}
 ])},querySelectorAll:selector=>selector.includes('extracted-profile-panel')?[job,sql,certificate,english]:
   selector.includes('jd-extracted-panel')?[jd1,jd2,missing]:[],
 querySelector:()=>null,addEventListener:(name,fn)=>events[name]=fn};
[job,certificate,english,jd1,jd2,missing].forEach(n=>n.parentElement=root);sql.parentElement=job;
vm.runInNewContext(source.slice(start,end)+';initializeComparisonHover(root);',{root,clearTimeout,setTimeout});
const all=[job,sql,certificate,english,jd1,jd2,missing];
const active=()=>all.filter(n=>n.classes.has('is-match-emphasized'));
function expect(nodes){const got=active();if(got.length!==nodes.length||nodes.some(n=>!got.includes(n)))throw Error('Incorrect linked highlights');}
events.pointerover({target:jd1});expect([sql,jd1]); // precise line, not whole job or another JD
events.pointerout({relatedTarget:null});expect([]);
events.pointerover({target:sql});expect([sql,certificate,jd1,jd2]); // one CV proof, multiple requirements
events.pointerout({relatedTarget:certificate});expect([sql,certificate,jd2]); // no transitive JD1
events.pointerout({relatedTarget:missing});expect([]);
events.focusin({target:certificate});expect([sql,certificate,jd2]);
events.keydown({key:'Escape'});expect([]);
events.focusin({target:jd1});events.focusout({relatedTarget:null});expect([]);
if(missing.tabIndex===0||english.tabIndex===0||job.tabIndex===0)throw Error('Unlinked item made interactive');
if(sql.tabIndex!==0||jd1.tabIndex!==0||certificate.tabIndex!==0)throw Error('Linked items not keyboard accessible');
"""
    source = Path(__file__).resolve().parents[1] / "static/comparison.js"
    subprocess.run([shutil.which("node"), "-e", script, str(source)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(not shutil.which("node"), reason="Node required for viewport geometry JavaScript")
def test_target_navigation_accounts_for_iframe_offset_and_sticky_header():
    script = r"""
const fs=require('fs'),vm=require('vm');
const source=fs.readFileSync(process.argv[1],'utf8');
const start=source.indexOf('function comparisonScreenRect(');
const end=source.indexOf('function createComparisonPreview(',start);
const context={};vm.createContext(context);vm.runInContext(source.slice(start,end),context);
let call;
const host={innerHeight:700,document:{querySelector:()=>({getBoundingClientRect:()=>({top:0,bottom:80})})},
 matchMedia:()=>({matches:false}),scrollBy:value=>call=value};
const frame={getBoundingClientRect:()=>({top:-1200,left:50})};
const node={ownerDocument:{defaultView:{frameElement:frame}},getBoundingClientRect:()=>({top:2000,bottom:2020,left:10,right:90})};
const rect=context.comparisonScreenRect(node,host);
if(rect.top!==800||rect.bottom!==820||rect.left!==60)throw Error('Missing iframe coordinate translation');
context.scrollComparisonTarget(node,host);
if(call.top!==460||call.behavior!=='smooth')throw Error('Target was not centered in actual viewport');
node.ownerDocument.defaultView=host;
host.matchMedia=()=>({matches:true});
node.getBoundingClientRect=()=>({top:500,bottom:1500,left:10,right:90});
context.scrollComparisonTarget(node,host);
if(call.top!==404||call.behavior!=='auto')throw Error('Sticky header or reduced-motion preference ignored');
"""
    source = Path(__file__).resolve().parents[1] / "static/comparison.js"
    subprocess.run([shutil.which("node"), "-e", script, str(source)], check=True, capture_output=True, text=True)
