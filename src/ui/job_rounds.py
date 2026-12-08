"""Create independent recruitment rounds without re-extracting the source JD."""
from copy import deepcopy
import json
import uuid

from .job_publication import first_publication_at


class RoundConflict(ValueError):
    pass


def create_round(conn, source, *, expected_version, expected_round, recruiter, weights, status,
                 open_at, close_at, max_submissions, timestamp, opened_at=None):
    """Allocate a group sequence and snapshots inside the caller's transaction."""
    group_id = source["recruitment_group_id"] or source["id"]
    first_round = not source["recruitment_group_id"]
    title = source["title"]
    updated = conn.execute(
        "update jobs set recruitment_group_id=?,version=version+1,updated_at=?,updated_by=? "
        "where id=? and recruiter_id=? and version=?",
        (group_id, timestamp, recruiter, source["id"], recruiter, expected_version),
    )
    if updated.rowcount != 1:
        raise RoundConflict("JD nguồn đã thay đổi. Hãy tải lại trang trước khi tạo đợt mới.")
    if first_round:
        conn.execute("insert into recruitment_round_groups (id,recruiter_id,base_title,next_round) values (?,?,?,2)",
                     (group_id, recruiter, title))
        conn.execute("update jobs set title=?,round_number=1 where id=?", (f"{title} - Đợt 1", source["id"]))
    group = conn.execute("select * from recruitment_round_groups where id=? and recruiter_id=?", (group_id, recruiter)).fetchone()
    if group is None:
        raise RoundConflict("Không tìm thấy nhóm đợt tuyển dụng.")
    number = int(group["next_round"])
    if number != expected_round:
        raise RoundConflict("Số đợt đã thay đổi. Hãy tải lại trang để kiểm tra trước khi tạo.")
    allocated = conn.execute("update recruitment_round_groups set next_round=next_round+1 where id=? and next_round=?",
                             (group_id, number))
    if allocated.rowcount != 1:
        raise RoundConflict("Một đợt khác vừa được tạo. Hãy tải lại trang.")
    new_id = str(uuid.uuid4())
    new_title = f"{group['base_title']} - Đợt {number}"
    jd_input = deepcopy(json.loads(source["jd_input"]))
    jd_input["normalized"]["weights"] = deepcopy(weights)
    conn.execute(
        "insert into jobs (id,recruiter_id,title,description,jd_input,status,open_at,close_at,last_opened_at,"
        "max_submissions,scoring_weights,jd_confirmed,jd_version,recruitment_group_id,round_number,updated_at,updated_by) "
        "values (?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?)",
        (new_id, recruiter, new_title, source["description"], json.dumps(jd_input, ensure_ascii=False), status,
         open_at, close_at, opened_at if status == "open" else None, max_submissions,
         json.dumps(weights), source["jd_confirmed"], group_id, number, timestamp, recruiter),
    )
    conn.execute("update jobs set first_published_at=? where id=?", (first_publication_at(None, open_at, status), new_id))
    snapshot = json.dumps({"title": new_title, "description": source["description"], "jd_input": jd_input,
                           "source_job_id": source["id"], "round_number": number}, ensure_ascii=False)
    conn.execute("insert into jd_versions (id,job_id,version,normalized_json,source_json,created_at,created_by) values (?,?,1,?,?,?,?)",
                 (f"{new_id}:v1", new_id, json.dumps(jd_input["normalized"], ensure_ascii=False), snapshot, timestamp, recruiter))
    return new_id
