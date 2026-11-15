"""Module đánh giá và so khớp CV - JD bằng Mô hình Ngôn ngữ Lớn (LLM).

Tuân thủ nghiêm ngặt:
- CV Schema: cv.schema.json (docs/modules/02-extract.md - 7 nhóm trường chuẩn)
- JD Schema: jd.schema.json (6 tiêu chí: skills, tools, experience, projects/project_domains, education_certifications, languages)
- Level Rubric: Khung cấp bậc chuẩn doanh nghiệp JDO GROUP (Fresher, Junior, Intermediate, Senior, Leader, Manager, Head)

Hỗ trợ 3 nhà cung cấp:
- Google Gemini (Gemini 2.0 Flash, Gemini 1.5 Flash, hoặc model tùy chỉnh)
- OpenAI (GPT-4o, GPT-4o-mini, o1, hoặc model tùy chỉnh)
- Anthropic Claude (Claude 3.5 Haiku, Claude 3.5 Sonnet, hoặc model tùy chỉnh)
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from src.common.key_rotator import KeyRotator, get_global_rotator


CORE_CRITERIA = (
    "skills",
    "tools",
    "experience",
    "projects",
    "education_certifications",
    "languages",
)

PROMPT_SYSTEM = """Bạn là chuyên gia thẩm định hồ sơ kỹ thuật và tuyển dụng nhân sự cấp cao.
Nhiệm vụ của bạn là đối chiếu thông tin giữa:
1. Hồ sơ ứng viên đã ẩn danh (CV JSON tuân thủ chuẩn cv.schema.json):
   - candidate_profile (target_role, total_years_experience, summary)
   - education (degree, major, institution [SCHOOL], gpa, years)
   - work_experience (company [ORGANIZATION], role, project_name, overview, start/end_date, technologies, responsibilities)
   - personal_projects (name, role, overview, start/end_date, technologies, responsibilities)
   - skills (technical_skills, tools, languages)
   - certifications (name, issuer, year, score)
   - uncertain_fields (các trường chưa chắc chắn từ bước trích xuất)
2. Bản mô tả công việc (JD JSON tuân thủ chuẩn jd.schema.json):
   - must_have (skills, tools, min_years_experience, education, certifications, languages, project_domains)
   - nice_to_have (skills, tools, education, certifications, languages, project_domains)
   - weights (trọng số 6 tiêu chí cốt lõi)
3. Khung tiêu chuẩn cấp bậc công ty (Level Rubric JSON):
   - Các cấp bậc: FRESHER (L0), JUNIOR (L1), INTERMEDIATE (L1.3), SENIOR (L2), LEADER (L3), MANAGER (L4), HEAD (L5)
   - Tuân thủ quy tắc ánh xạ và suy luận nghiệp vụ (cv_derivation_rules):
     + Kinh nghiệm: So khớp total_years_experience với derived_years.
     + Dự án: Phân loại theo thời lượng (ngắn hạn: dưới 6 tháng, trung hạn: 6 đến 12 tháng, dài hạn: trên 12 tháng). Dự án thiếu ngày chỉ tính vào tổng dự án, không tự gán trung/dài hạn.
     + Quy mô đội ngũ (team_size): Ưu tiên dự án ứng viên giữ vai trò quản lý/dẫn dắt; nếu thiếu bằng chứng trả về not_evidenced, không trừ điểm hạ cấp.

Lưu ý nghiệp vụ đặc thù:
- Tiêu chí 'projects' trong đánh giá đối chiếu trực tiếp với 'project_domains' trong JD và các dự án trong 'personal_projects' + 'work_experience' của CV.
- Chỉ đánh giá dựa trên bằng chứng kỹ thuật có trong CV, không suy đoán dữ liệu thiếu.
- Bỏ qua các thông tin mềm không có bằng chứng kỹ thuật.

BẮT BUỘC: Chỉ trả về một đối tượng JSON duy nhất theo đúng cấu trúc sau, không kèm bất kỳ giải thích, lời chào hay markdown code fence:
{
  "candidate_level": {
    "level": "JUNIOR",
    "confidence": 0.85,
    "rationale": "Lý giải ngắn gọn căn cứ xác định cấp bậc",
    "evidence": ["Bằng chứng 1 từ CV", "Bằng chứng 2 từ CV"],
    "not_evidenced": ["Tiêu chuẩn cấp bậc chưa thấy bằng chứng trong hồ sơ"]
  },
  "jd_level": {
    "level": "JUNIOR",
    "confidence": 0.90,
    "rationale": "Lý giải cấp bậc mà JD đòi hỏi",
    "evidence": ["Yêu cầu kinh nghiệm và kỹ năng trong JD"]
  },
  "overall_fit_percent": 82.5,
  "level_fit_percent": 90.0,
  "axis_scores": {
    "skills": 85.0,
    "tools": 80.0,
    "experience": 80.0,
    "projects": 85.0,
    "education_certifications": 90.0,
    "languages": 75.0
  },
  "evidence": [
    "Bằng chứng phù hợp 1",
    "Bằng chứng phù hợp 2"
  ],
  "gaps": [
    "Điểm chưa đạt hoặc thiếu hụt 1",
    "Điểm chưa đạt hoặc thiếu hụt 2"
  ],
  "interview_questions": [
    "Câu hỏi phỏng vấn đề xuất 1",
    "Câu hỏi phỏng vấn đề xuất 2"
  ],
  "summary_comment": "Nhận xét tổng quan về mức độ phù hợp và đề xuất cho hội đồng tuyển dụng."
}
"""


def get_default_level_rubric() -> Dict[str, Any]:
    """Khung cấp bậc chuẩn kỹ thuật doanh nghiệp dựa trên chính sách JDO2025WP001."""
    rubric_file = Path(__file__).resolve().parents[2] / "data" / "rubrics" / "rubric_jdo_levels.json"
    if rubric_file.exists():
        try:
            with open(rubric_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if "levels" not in data and "ranking_levels" in data:
                    data["levels"] = data["ranking_levels"]
                return data
        except Exception:
            pass

    fallback = {
    "schema_version": "1.0",
    "rubric_id": "JDO_GROUP_LEVEL_RUBRIC_2025",
    "rubric_metadata": {
        "rubric_type": "CONDENSED_ENTRY_THRESHOLD",
        "document_source": {
            "document_code": "JDO2025WP001",
            "document_title": "Chính sách Phúc lợi & Khung tiêu chuẩn năng lực nhân sự",
            "organization": "JDO GROUP",
            "effective_year": 2025
        },
        "rule_of_evaluation": {
            "entry_threshold_rule": "Mỗi cấp bậc lấy điều kiện của Phân cấp 1 (Sub-level 1) làm ngưỡng tối thiểu để bước vào cấp. Các tiêu chí nâng cao thuộc phân cấp 2 hoặc 3 được coi là định hướng phát triển, không phải điều kiện tiên quyết bắt buộc đồng thời.",
            "rounding_rule": "Số năm quy đổi từ số giờ làm việc chuẩn (derived_years = min_hours / 2080) được làm tròn nửa lên (Round Half Up) chính xác 2 chữ số thập phân (ví dụ: 6.500h / 2.080 = 3,125 làm tròn thành 3,13 năm; 16.500h / 2.080 = 7,9327 làm tròn thành 7,93 năm)."
        },
        "excluded_levels": [
            {
                "title": "Principal",
                "reason": "Xuất hiện tại trang 2, 13, 28 trong văn bản JDO2025WP001 nhưng là lộ trình chuyên gia độc lập (Individual Contributor track), không thuộc khung cấp bậc quản lý / kỹ thuật bậc thang tiêu chuẩn từ Cấp 0 đến Cấp 5 của đợt tuyển dụng này."
            },
            {
                "title": "C Level",
                "reason": "Văn bản gốc JDO2025WP001 ghi chú 'C Level, tài liệu riêng', thuộc quy chế quản trị và bổ nhiệm riêng của Ban Giám đốc, không nằm trong tài liệu này."
            }
        ],
        "cv_derivation_rules": {
            "experience_rule": {
                "cv_source_field": "candidate_profile.total_years_experience.value",
                "formula": "candidate_profile.total_years_experience.value >= derived_years",
                "precision_and_tolerance_policy": "Nếu hệ thống trích xuất CV áp dụng bước nhảy làm tròn 0,5 năm (0.5-year step rounding: 1.0, 1.5, 2.0...), áp dụng dung sai một chiều có lợi cho ứng viên: (total_years_experience.value + 0.25) >= derived_years. Nếu hệ thống trích xuất ra số thực chính xác dựa trên mốc thời gian (ví dụ 1.58 năm trong file gold), so sánh trực tiếp không dùng dung sai bước nhảy.",
                "note": "Dung sai +0.25 là chính sách khoan dung 1 chiều có lợi cho ứng viên nhằm bù trừ độ lệch bước làm tròn 0,5 năm."
            },
            "project_count_and_scale_rule": {
                "cv_source_fields": [
                    "work_experience[].projects[]",
                    "personal_projects[]"
                ],
                "project_role_source": {
                    "work_projects": "Lấy từ work_experience[].role tại vị trí làm việc tương ứng",
                    "personal_projects": "Lấy từ personal_projects[].role"
                },
                "evidence_sufficiency": "Dự án được tính là có bằng chứng hợp lệ khi có tên dự án (name hoặc project_name) và có ít nhất một trong hai trường: technologies (danh sách không rỗng) hoặc responsibilities (danh sách không rỗng).",
                "duration_calculation": "duration_months = (end_date.year - start_date.year) * 12 + (end_date.month - start_date.month). Nếu is_current: true hoặc end_date: null tại công việc hiện tại, lấy ngày đánh giá hiện tại.",
                "project_scale_classification": {
                    "research_group_operational_definition_note": "Định nghĩa quy mô dự án theo thời lượng (ngắn hạn: dưới 6 tháng, trung hạn: từ 6 đến 12 tháng, dài hạn: trên 12 tháng) là định nghĩa nghiệp vụ bổ sung của nhóm nghiên cứu nhằm phục vụ tính toán tự động, không thuộc nội dung văn bản gốc JDO2025WP001.",
                    "short_term": "duration_months < 6",
                    "medium_term": "duration_months >= 6 và duration_months <= 12",
                    "long_term": "duration_months > 12"
                },
                "counting_functions": {
                    "total_projects_completed": "Đếm toàn bộ các dự án hợp lệ thỏa mãn điều kiện đủ bằng chứng.",
                    "count_medium_term_projects": "Đếm các dự án hợp lệ có duration_months nằm trong khoảng [6, 12].",
                    "count_long_term_projects": "Đếm các dự án hợp lệ có duration_months > 12."
                },
                "missing_date_policy": "Nếu dự án thiếu start_date hoặc end_date, chỉ tính vào total_projects_completed, không tự gán vào nhóm trung hạn hoặc dài hạn (chính sách fail-closed, an toàn đóng).",
                "cross_department_policy": "Từ khóa nhận diện dự án liên phòng ban: ['liên phòng ban', 'liên bộ phận', 'cross-department', 'cross-functional', 'đa bộ phận']. Yêu cầu dự án liên phòng ban không dùng làm bộ lọc cứng (hard filter) loại trừ hồ sơ mà chuyển sang thẩm định định tính trong phỏng vấn."
            },
            "team_size_rule": {
                "cv_source_fields": [
                    "work_experience[].projects[].team_size",
                    "personal_projects[].team_size"
                ],
                "path_correction_note": "team_size nằm ở cấp project (work_experience[].projects[].team_size), không nằm ở cấp work_experience.",
                "two_step_aggregation_algorithm": [
                    "Bước 1 (Ưu tiên vai trò quản lý): Lọc các dự án mà vai trò (role) của ứng viên chứa từ khóa dẫn dắt/quản lý: ['lead', 'leader', 'quản lý', 'trưởng nhóm', 'tech lead', 'team lead', 'manager', 'pm', 'project manager']. Nếu có các dự án này với team_size hợp lệ (> 0), lấy giá trị max(team_size) trong nhóm này làm candidate_team_size.",
                    "Bước 2 (Fallback - Toàn bộ dự án): Nếu không có dự án nào có vai trò quản lý chứa team_size, lấy max(team_size) trên toàn bộ các dự án có khai báo.",
                    "Bước 3 (Thiếu bằng chứng): Nếu toàn bộ các dự án đều có team_size là null hoặc không khai báo, trả về trạng thái 'not_evidenced', không gán bằng 0, không trừ điểm hạ cấp và đưa vào câu hỏi phỏng vấn cần xác minh."
                ]
            }
        }
    },
    "ranking_levels": [
        {
            "level_id": "L0_FRESHER",
            "company_rank": "Cấp 0",
            "sub_level": "Fresher 1",
            "title": "Fresher",
            "cv_scorable_criteria": {
                "min_hours": 0,
                "derived_years": 0.0,
                "source_page": 3,
                "min_team_size": 0,
                "min_projects_completed": 0,
                "language_certificate": {
                    "source_page": 3,
                    "ielts_min": 3.0,
                    "ielts_max": 4.0,
                    "toeic_min": 225,
                    "toeic_max": 405
                }
            },
            "internal_kpi": {
                "scorable_from_cv": False,
                "items": [
                    {
                        "criterion": "Tỷ lệ phát sinh lỗi dưới 3%",
                        "source_page": 5
                    },
                    {
                        "criterion": "Đạt 3 văn hóa lõi và ghi nhớ 5 nguyên tắc công ty",
                        "source_page": 5
                    }
                ]
            },
            "qualitative_reference": [
                "Hiểu yêu cầu công việc và hoàn thành công việc đúng thời hạn (trang 3)"
            ]
        },
        {
            "level_id": "L1_JUNIOR",
            "company_rank": "Cấp 1",
            "sub_level": "Junior 1",
            "title": "Junior",
            "cv_scorable_criteria": {
                "min_hours": 5200,
                "derived_years": 2.5,
                "source_page": 5,
                "min_team_size": 0,
                "min_projects_completed": 0,
                "language_certificate": {
                    "source_page": 5,
                    "ielts_min": 4.0,
                    "ielts_max": 5.0,
                    "toeic_min": 405,
                    "toeic_max": 600
                }
            },
            "internal_kpi": {
                "scorable_from_cv": False,
                "items": [
                    {
                        "criterion": "Tỷ lệ hoàn thành trước hạn đạt 35% và không trễ hạn liên tiếp 6 tháng",
                        "source_page": 6
                    },
                    {
                        "criterion": "Đạt đánh giá văn hóa L1 định kỳ 6 tháng một lần",
                        "source_page": 6
                    }
                ]
            },
            "qualitative_reference": [
                "Có khả năng làm việc độc lập tại các dự án nhỏ (trang 6, trang 23)",
                "Đủ năng lực tham gia hoàn thành ít nhất 2 dự án trung hạn ở mốc Junior 3 (trang 7)"
            ]
        },
        {
            "level_id": "L1_INTERMEDIATE",
            "company_rank": "Cấp 1",
            "sub_level": "Intermediate 1",
            "title": "Intermediate",
            "cv_scorable_criteria": {
                "min_hours": 6500,
                "derived_years": 3.13,
                "source_page": 8,
                "min_team_size": 0,
                "min_team_size_advanced": 3,
                "advanced_team_size_source_page": 8,
                "min_projects_completed": 1,
                "project_scale": "medium_term",
                "project_source_page": 8,
                "language_certificate": {
                    "source_page": 7,
                    "ielts_min": 5.0,
                    "ielts_max": 6.0,
                    "toeic_min": 600,
                    "toeic_max": 750
                }
            },
            "internal_kpi": {
                "scorable_from_cv": False,
                "items": [
                    {
                        "criterion": "Tỷ lệ phát sinh lỗi dưới 2%",
                        "source_page": 9
                    },
                    {
                        "criterion": "Giải quyết trên 90% vấn đề chuyên môn phát sinh",
                        "source_page": 10
                    },
                    {
                        "criterion": "Hiệu suất công việc tối thiểu 100% trong 3 kỳ liên tiếp",
                        "source_page": 10
                    }
                ]
            },
            "qualitative_reference": [
                "Có khả năng hoàn thành độc lập 1 dự án trung hạn hoặc đóng góp hiệu quả vào dự án nhóm (trang 8)",
                "Đủ năng lực quản lý ít nhất 3 thành viên ở mốc Intermediate 2 (trang 8) hoặc 6 thành viên ở mốc Intermediate 3 (trang 9)"
            ]
        },
        {
            "level_id": "L2_SENIOR",
            "company_rank": "Cấp 2",
            "sub_level": "Senior 1",
            "title": "Senior",
            "cv_scorable_criteria": {
                "min_hours": 16500,
                "derived_years": 7.93,
                "source_page": 11,
                "min_team_size": 8,
                "team_size_source_page": 11,
                "min_projects_completed": 4,
                "project_scale": "medium_term",
                "project_source_page": 11,
                "language_certificate": {
                    "source_page": 11,
                    "ielts_min": 6.0,
                    "ielts_max": 6.5,
                    "toeic_min": 750,
                    "toeic_max": 850
                }
            },
            "internal_kpi": {
                "scorable_from_cv": False,
                "items": [
                    {
                        "criterion": "Tỷ lệ phát sinh lỗi trong công việc dưới 1%",
                        "source_page": 11
                    },
                    {
                        "criterion": "Đạt đánh giá văn hóa L2 định kỳ 6 tháng một lần",
                        "source_page": 11
                    }
                ]
            },
            "qualitative_reference": [
                "Quản lý ít nhất 8 thành viên ở mốc Senior 1 (trang 11), 10 thành viên ở Senior 2 (trang 12), 15 thành viên ở Senior 3 (trang 12)",
                "Hoàn thành quản lý ít nhất 4 dự án trung hạn ở Senior 1 (trang 11) và 6 dự án ở Senior 2 (trang 12)"
            ]
        },
        {
            "level_id": "L3_LEADER",
            "company_rank": "Cấp 3",
            "sub_level": "Leader 1",
            "title": "Leader",
            "cv_scorable_criteria": {
                "min_hours": None,
                "derived_years": None,
                "hours_note": "File gốc không quy định số giờ cho cấp Leader",
                "min_team_size": 20,
                "team_size_source_page": 14,
                "min_projects_completed": 0,
                "language_certificate": {
                    "source_page": 14,
                    "ielts_min": 6.5,
                    "ielts_max": 7.0,
                    "toeic_min": None,
                    "toeic_max": None
                }
            },
            "internal_kpi": {
                "scorable_from_cv": False,
                "items": [
                    {
                        "criterion": "Nhóm do Leader quản lý vượt hiệu suất 120%",
                        "source_page": 29
                    },
                    {
                        "criterion": "Đạt đánh giá văn hóa L3 định kỳ 6 tháng một lần",
                        "source_page": 14
                    }
                ]
            },
            "qualitative_reference": [
                "Đạt kết quả xuất sắc trong ít nhất 2 dự án liên phòng ban (trang 14) - thẩm định định tính trong phỏng vấn",
                "Quản lý nhóm lớn ít nhất 20 thành viên (trang 14) hoặc quản lý cùng lúc nhiều nhóm nhỏ đa chức năng (trang 15)"
            ]
        },
        {
            "level_id": "L4_MANAGER",
            "company_rank": "Cấp 4",
            "sub_level": "Manager 1",
            "title": "Manager",
            "cv_scorable_criteria": {
                "min_hours": None,
                "derived_years": None,
                "hours_note": "File gốc không quy định số giờ cho cấp Manager",
                "min_team_size": None,
                "team_size_note": "Mốc vào cấp Manager 1 không quy định số lượng nhân sự cứng; mốc 50 thành viên là tiêu chuẩn nâng cao thuộc phân cấp Manager 2 (trang 17)",
                "min_projects_completed": 0,
                "language_certificate": {
                    "source_page": 16,
                    "ielts_min": 7.5,
                    "ielts_max": 8.0,
                    "toeic_min": None,
                    "toeic_max": None
                }
            },
            "internal_kpi": {
                "scorable_from_cv": False,
                "items": [
                    {
                        "criterion": "Phòng ban đạt hiệu quả vượt 130% hiệu suất",
                        "source_page": 31
                    },
                    {
                        "criterion": "Đạt đánh giá văn hóa L4 định kỳ 6 tháng một lần",
                        "source_page": 16
                    }
                ]
            },
            "qualitative_reference": [
                "Quản lý nhóm lớn ít nhất 50 thành viên ở mốc Manager 2 (trang 17)",
                "Chịu trách nhiệm quản lý các chỉ số con người, vận hành và tài chính (trang 16)"
            ]
        },
        {
            "level_id": "L5_HEAD",
            "company_rank": "Cấp 5",
            "sub_level": "Head 1",
            "title": "Head of Department",
            "cv_scorable_criteria": {
                "min_hours": None,
                "derived_years": None,
                "hours_note": "File gốc không quy định số giờ cho cấp Head of Department",
                "min_team_size": None,
                "team_size_note": "Mốc vào cấp Head 1 quản lý toàn bộ phòng ban, không quy định số nhân sự cứng; mốc 100 thành viên là tiêu chuẩn nâng cao thuộc phân cấp H2 (trang 18)",
                "min_projects_completed": 0,
                "language_certificate": None,
                "language_note": "File gốc không quy định dải điểm ngoại ngữ tại tiêu đề trang 18"
            },
            "internal_kpi": {
                "scorable_from_cv": False,
                "items": [
                    {
                        "criterion": "Bộ phận đạt xuất sắc trong kỳ báo cáo năm",
                        "source_page": 33
                    },
                    {
                        "criterion": "Đạt đánh giá văn hóa L5 định kỳ 6 tháng một lần",
                        "source_page": 18
                    }
                ]
            },
            "qualitative_reference": [
                "Quản lý nhóm lớn ít nhất 100 thành viên ở mốc H2 (trang 18)",
                "Quản lý toàn bộ hoạt động của phòng ban, giám sát kết quả và quản lý ngân sách dài hạn (trang 18)"
            ]
        }
    ]
    }
    # Keep the API contract identical whether the private rubric file is
    # present on a workstation or the safe built-in fallback is used in CI.
    fallback["levels"] = fallback["ranking_levels"]
    return fallback


def extract_clean_json(raw_text: str) -> Dict[str, Any]:
    """Bóc tách đối tượng JSON chuẩn từ chuỗi phản hồi của LLM."""
    text = (raw_text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        text = text[first_brace : last_brace + 1]

    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except Exception as exc:
        raise ValueError(f"Không thể phân tích JSON từ phản hồi LLM: {str(exc)}") from exc
    raise ValueError("Phản hồi của LLM không phải là đối tượng JSON hợp lệ.")


def validate_and_normalize_assessment(data: Dict[str, Any]) -> Dict[str, Any]:
    """Chuẩn hóa dữ liệu trả về từ LLM đảm bảo tuân thủ cấu trúc."""
    candidate_level = data.get("candidate_level") or {}
    jd_level = data.get("jd_level") or {}
    axis_scores = data.get("axis_scores") or {}

    normalized_axes: Dict[str, Optional[float]] = {}
    for crit in CORE_CRITERIA:
        val = axis_scores.get(crit)
        if val is None or val == "":
            normalized_axes[crit] = None
        else:
            try:
                num = float(val)
                normalized_axes[crit] = max(0.0, min(100.0, round(num, 1)))
            except (ValueError, TypeError):
                normalized_axes[crit] = None

    def _clean_str_list(items: Any) -> List[str]:
        if not isinstance(items, list):
            return []
        return [str(x).strip() for x in items if str(x).strip()]

    return {
        "candidate_level": {
            "level": str(candidate_level.get("level") or "CHƯA XÁC ĐỊNH").upper(),
            "confidence": float(candidate_level.get("confidence") or 0.8),
            "rationale": str(candidate_level.get("rationale") or "").strip(),
            "evidence": _clean_str_list(candidate_level.get("evidence")),
            "not_evidenced": _clean_str_list(candidate_level.get("not_evidenced")),
        },
        "jd_level": {
            "level": str(jd_level.get("level") or "CHƯA XÁC ĐỊNH").upper(),
            "confidence": float(jd_level.get("confidence") or 0.8),
            "rationale": str(jd_level.get("rationale") or "").strip(),
            "evidence": _clean_str_list(jd_level.get("evidence")),
        },
        "overall_fit_percent": round(float(data.get("overall_fit_percent") or 0.0), 1),
        "level_fit_percent": round(float(data.get("level_fit_percent") or 0.0), 1),
        "axis_scores": normalized_axes,
        "evidence": _clean_str_list(data.get("evidence")),
        "gaps": _clean_str_list(data.get("gaps")),
        "interview_questions": _clean_str_list(data.get("interview_questions")),
        "summary_comment": str(data.get("summary_comment") or "").strip(),
    }


def _filter_rubric_for_model(rubric_data: Dict[str, Any]) -> Dict[str, Any]:
    """Lược bỏ metadata lưu trữ/nghiên cứu (trang tham chiếu, văn bản mô tả loại trừ)
    nhưng giữ nguyên 100% luật suy luận nghiệp vụ (cv_derivation_rules), quy tắc đánh giá
    và các trường số của từng level để gửi cho mô hình LLM."""
    if not isinstance(rubric_data, dict):
        return rubric_data

    metadata = rubric_data.get("rubric_metadata", {})
    clean_metadata = {
        "rule_of_evaluation": metadata.get("rule_of_evaluation", {}),
        "cv_derivation_rules": metadata.get("cv_derivation_rules", {}),
    }

    levels_source = rubric_data.get("ranking_levels") or rubric_data.get("levels", [])
    clean_levels = []
    for lvl in levels_source:
        if not isinstance(lvl, dict):
            continue
        c_crit = lvl.get("cv_scorable_criteria", {})
        clean_c_crit = {
            "min_hours": c_crit.get("min_hours"),
            "derived_years": c_crit.get("derived_years"),
            "min_team_size": c_crit.get("min_team_size"),
            "min_projects_completed": c_crit.get("min_projects_completed", 0),
            "project_scale": c_crit.get("project_scale"),
        }
        lang = c_crit.get("language_certificate")
        if isinstance(lang, dict):
            clean_c_crit["language_certificate"] = {
                "ielts_min": lang.get("ielts_min"),
                "ielts_max": lang.get("ielts_max"),
                "toeic_min": lang.get("toeic_min"),
                "toeic_max": lang.get("toeic_max"),
            }

        clean_levels.append({
            "level_id": lvl.get("level_id") or lvl.get("code"),
            "company_rank": lvl.get("company_rank") or lvl.get("label"),
            "sub_level": lvl.get("sub_level"),
            "title": lvl.get("title") or lvl.get("label"),
            "cv_scorable_criteria": clean_c_crit,
            "qualitative_reference": lvl.get("qualitative_reference") or lvl.get("criteria", {}),
        })

    return {
        "rubric_id": rubric_data.get("rubric_id", "JDO_GROUP_LEVEL_RUBRIC_2025"),
        "rubric_rules": clean_metadata,
        "ranking_levels": clean_levels,
    }


def _build_user_prompt(
    cv_data: Dict[str, Any], jd_data: Dict[str, Any], rubric_data: Dict[str, Any]
) -> str:
    """Tạo payload nội dung đầu vào gửi cho LLM bám sát 7 nhóm CV và 6 tiêu chí JD."""
    # Bóc tách CV theo chuẩn 7 nhóm của cv.schema.json
    clean_cv = {
        "candidate_profile": {
            "target_role": cv_data.get("candidate_profile", {}).get("target_role"),
            "total_years_experience": cv_data.get("candidate_profile", {}).get(
                "total_years_experience"
            ),
            "summary": cv_data.get("candidate_profile", {}).get("summary"),
        },
        "skills": {
            "technical_skills": cv_data.get("skills", {}).get("technical_skills", []),
            "tools": cv_data.get("skills", {}).get("tools", []),
            "languages": cv_data.get("skills", {}).get("languages", []),
        },
        "education": cv_data.get("education", []),
        "work_experience": [
            {
                "role": exp.get("role"),
                "company": exp.get("company"),
                "project_name": exp.get("project_name"),
                "projects": exp.get("projects", []),
                "team_size": exp.get("team_size"),
                "overview": exp.get("overview"),
                "start_date": exp.get("start_date"),
                "end_date": exp.get("end_date"),
                "is_current": exp.get("is_current"),
                "technologies": exp.get("technologies", []),
                "responsibilities": exp.get("responsibilities", []),
            }
            for exp in cv_data.get("work_experience", [])
            if isinstance(exp, dict)
        ],
        "personal_projects": [
            {
                "name": proj.get("name"),
                "role": proj.get("role"),
                "team_size": proj.get("team_size"),
                "overview": proj.get("overview"),
                "start_date": proj.get("start_date"),
                "end_date": proj.get("end_date"),
                "technologies": proj.get("technologies", []),
                "responsibilities": proj.get("responsibilities", []),
            }
            for proj in cv_data.get("personal_projects", [])
            if isinstance(proj, dict)
        ],
        "certifications": cv_data.get("certifications", []),
        "uncertain_fields": cv_data.get("uncertain_fields", []),
    }

    # Bóc tách JD theo chuẩn jd.schema.json
    clean_jd = {
        "title": jd_data.get("title"),
        "role": jd_data.get("role"),
        "must_have": {
            "skills": jd_data.get("must_have", {}).get("skills", []),
            "tools": jd_data.get("must_have", {}).get("tools", []),
            "min_years_experience": jd_data.get("must_have", {}).get("min_years_experience"),
            "education": jd_data.get("must_have", {}).get("education", []),
            "certifications": jd_data.get("must_have", {}).get("certifications", []),
            "languages": jd_data.get("must_have", {}).get("languages", []),
            "project_domains": jd_data.get("must_have", {}).get("project_domains", []),
        },
        "nice_to_have": {
            "skills": jd_data.get("nice_to_have", {}).get("skills", []),
            "tools": jd_data.get("nice_to_have", {}).get("tools", []),
            "education": jd_data.get("nice_to_have", {}).get("education", []),
            "certifications": jd_data.get("nice_to_have", {}).get("certifications", []),
            "languages": jd_data.get("nice_to_have", {}).get("languages", []),
            "project_domains": jd_data.get("nice_to_have", {}).get("project_domains", []),
        },
        "responsibilities": jd_data.get("responsibilities", []),
        "weights": jd_data.get("weights", {
            "skills": 0.3,
            "tools": 0.25,
            "experience": 0.2,
            "projects": 0.1,
            "education_certifications": 0.1,
            "languages": 0.05,
        }),
    }

    payload = {
        "canonical_anonymized_cv": clean_cv,
        "canonical_job_description": clean_jd,
        "company_level_rubric": _filter_rubric_for_model(rubric_data),
    }

    return (
        "Hãy đánh giá hồ sơ ứng viên dưới đây so với JD và Khung cấp bậc chuẩn:\n\n"
        + json.dumps(payload, ensure_ascii=False, indent=2)
    )


def call_gemini(
    api_key: str,
    model_name: str,
    cv_data: Dict[str, Any],
    jd_data: Dict[str, Any],
    rubric_data: Dict[str, Any],
    base_url: Optional[str] = None,
    timeout: float = 60.0,
) -> Dict[str, Any]:
    """Gọi API Google Gemini với cơ chế xoay vòng key khi hết hạn ngạch."""
    model = (model_name.strip() or os.getenv("LLM_MODEL") or os.getenv("GEMINI_MODEL") or "gemini-2.0-flash").strip().lower()
    raw_keys = [k.strip() for k in api_key.split(",") if k.strip()] if api_key.strip() else []
    rotator = KeyRotator(raw_keys) if raw_keys else get_global_rotator()
    if not rotator.has_keys():
        raise ValueError("Chưa cung cấp API Key cho Google Gemini.")

    root_url = (base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
    prompt = _build_user_prompt(cv_data, jd_data, rubric_data)

    body = {
        "system_instruction": {"parts": [{"text": PROMPT_SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.1,
        },
    }
    payload_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")
    attempts = max(1, len(rotator.keys))

    for attempt in range(attempts):
        key = rotator.get_current_key()
        url = f"{root_url}/models/{quote(model)}:generateContent?key={quote(key)}"
        req = Request(
            url,
            data=payload_bytes,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = extract_clean_json(raw_text)
            return validate_and_normalize_assessment(parsed)
        except HTTPError as exc:
            err_msg = exc.read().decode("utf-8", errors="ignore")
            is_quota = exc.code == 429 or (exc.code == 403 and "quota" in err_msg.lower())
            if is_quota and attempt < attempts - 1:
                rotator.rotate_on_quota_exceeded(key)
                time.sleep(1.0)
                continue
            raise RuntimeError(f"Lỗi gọi Gemini API (HTTP {exc.code}): {err_msg[:400]}") from exc
        except Exception as exc:
            raise RuntimeError(f"Lỗi xử lý Gemini: {str(exc)}") from exc


def call_openai(
    api_key: str,
    model_name: str,
    cv_data: Dict[str, Any],
    jd_data: Dict[str, Any],
    rubric_data: Dict[str, Any],
    base_url: Optional[str] = None,
    timeout: float = 60.0,
) -> Dict[str, Any]:
    """Gọi API OpenAI (hoặc OpenAI-compatible proxy/relay)."""
    model = model_name.strip() or "gpt-4o-mini"
    key = api_key.strip() or os.getenv("OPENAI_API_KEY", "")
    if not key:
        raise ValueError("Chưa cung cấp API Key cho OpenAI.")

    root_url = (base_url or "https://api.openai.com/v1").rstrip("/")
    url = f"{root_url}/chat/completions"

    prompt = _build_user_prompt(cv_data, jd_data, rubric_data)

    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": PROMPT_SYSTEM},
            {"role": "user", "content": prompt},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
    }

    req = Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        raw_text = data["choices"][0]["message"]["content"]
        parsed = extract_clean_json(raw_text)
        return validate_and_normalize_assessment(parsed)
    except HTTPError as exc:
        err_msg = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Lỗi gọi OpenAI API (HTTP {exc.code}): {err_msg[:400]}") from exc
    except Exception as exc:
        raise RuntimeError(f"Lỗi xử lý OpenAI: {str(exc)}") from exc


def call_claude(
    api_key: str,
    model_name: str,
    cv_data: Dict[str, Any],
    jd_data: Dict[str, Any],
    rubric_data: Dict[str, Any],
    base_url: Optional[str] = None,
    timeout: float = 60.0,
) -> Dict[str, Any]:
    """Gọi API Anthropic Claude."""
    model = model_name.strip() or "claude-3-5-haiku-20241022"
    key = api_key.strip() or os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        raise ValueError("Chưa cung cấp API Key cho Anthropic Claude.")

    root_url = (base_url or "https://api.anthropic.com/v1").rstrip("/")
    url = f"{root_url}/messages"

    prompt = _build_user_prompt(cv_data, jd_data, rubric_data)

    body = {
        "model": model,
        "max_tokens": 4096,
        "temperature": 0.1,
        "system": PROMPT_SYSTEM,
        "messages": [
            {"role": "user", "content": prompt}
        ],
    }

    req = Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        raw_text = data["content"][0]["text"]
        parsed = extract_clean_json(raw_text)
        return validate_and_normalize_assessment(parsed)
    except HTTPError as exc:
        err_msg = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Lỗi gọi Claude API (HTTP {exc.code}): {err_msg[:400]}") from exc
    except Exception as exc:
        raise RuntimeError(f"Lỗi xử lý Claude: {str(exc)}") from exc


def generate_mock_assessment(
    provider_name: str,
    model_name: str,
    cv_data: Dict[str, Any],
    jd_data: Dict[str, Any],
    rubric_data: Dict[str, Any],
) -> Dict[str, Any]:
    """Sinh dữ liệu đánh giá giả lập (Mock) phục vụ kiểm thử nhanh không tốn token."""
    jd_role = jd_data.get("role") or jd_data.get("title") or "Kỹ sư phần mềm"
    exp_years = float(cv_data.get("candidate_profile", {}).get("total_years_experience", {}).get("value") or 1.5)

    if exp_years < 1:
        level = "FRESHER"
        fit = 74.0
    elif exp_years < 3:
        level = "JUNIOR" if provider_name != "gemini" else "MIDDLE"
        fit = 83.5
    elif exp_years < 5:
        level = "MIDDLE"
        fit = 88.0
    else:
        level = "SENIOR"
        fit = 92.5

    return {
        "candidate_level": {
            "level": level,
            "confidence": 0.88,
            "rationale": f"Hồ sơ ứng viên thể hiện {exp_years} năm kinh nghiệm thực tế, năng lực kỹ thuật và sản phẩm dự án phù hợp với chuẩn cấp bậc {level}.",
            "evidence": [
                f"Kinh nghiệm làm việc được ghi nhận trong hồ sơ: {exp_years} năm",
                "Có các dự án thực tế liên quan trực tiếp đến công nghệ yêu cầu trong JD",
                "Nắm vững kỹ năng và quy trình phát triển/kiểm thử phần mềm",
            ],
            "not_evidenced": [
                "Chưa ghi nhận kinh nghiệm quản lý hoặc hướng dẫn kỹ thuật cho thành viên khác",
                "Chưa có chứng chỉ quốc tế chuyên sâu",
            ],
        },
        "jd_level": {
            "level": "JUNIOR",
            "confidence": 0.92,
            "rationale": f"Bản mô tả công việc {jd_role} đòi hỏi tối thiểu {jd_data.get('must_have', {}).get('min_years_experience', 1)} năm kinh nghiệm và kỹ năng làm việc độc lập trên module.",
            "evidence": [
                f"Yêu cầu kinh nghiệm từ {jd_data.get('must_have', {}).get('min_years_experience', 1)} năm",
                f"Kỹ năng bắt buộc (must-have): {', '.join(jd_data.get('must_have', {}).get('skills', [])[:3]) or 'Không ghi cụ thể'}",
            ],
        },
        "overall_fit_percent": fit,
        "level_fit_percent": 88.0,
        "axis_scores": {
            "skills": 85.0,
            "tools": 80.0,
            "experience": 85.0,
            "projects": 80.0,
            "education_certifications": 90.0,
            "languages": 75.0,
        },
        "evidence": [
            f"Ứng viên có kỹ năng thực tế khớp với vị trí {jd_role}",
            "Nắm vững các công cụ và quy trình làm việc theo yêu cầu",
            "Dự án cá nhân thể hiện tư duy thiết kế và hoàn thành tính năng tốt",
        ],
        "gaps": [
            "Cần kiểm tra sâu hơn về khả năng xử lý bài toán hiệu năng cao",
            "Kinh nghiệm làm việc trong môi trường đa chức năng còn ít",
        ],
        "interview_questions": [
            "Ứng viên hãy chia sẻ thách thức kỹ thuật lớn nhất từng gặp phải trong dự án gần đây và cách giải quyết?",
            "Quy trình tự động hóa kiểm thử hoặc code review của ứng viên tại công ty trước diễn ra như thế nào?",
            "Nếu gặp một yêu cầu kỹ thuật chưa từng làm, bạn sẽ tiếp cận và triển khai ra sao?",
        ],
        "summary_comment": f"Đánh giá giả lập từ mô hình {model_name} ({provider_name}): Ứng viên có tiềm năng tốt, đạt mức {level} và đáp ứng khoảng {fit}% yêu cầu của vị trí {jd_role}.",
    }


def evaluate_single(
    provider_name: str,
    config: Dict[str, Any],
    cv_data: Dict[str, Any],
    jd_data: Dict[str, Any],
    rubric_data: Dict[str, Any],
    use_mock: bool = False,
) -> Dict[str, Any]:
    """Thực thi đánh giá cho một nhà cung cấp."""
    model = config.get("model", "").strip()
    api_key = config.get("api_key", "").strip()
    base_url = config.get("base_url", "").strip() or None

    if use_mock:
        return {
            "provider": provider_name,
            "model": model or f"{provider_name}-default",
            "status": "SUCCESS",
            "is_mock": True,
            "assessment": generate_mock_assessment(
                provider_name, model or f"{provider_name}-default", cv_data, jd_data, rubric_data
            ),
            "error": None,
        }

    try:
        if provider_name == "gemini":
            assessment = call_gemini(
                api_key=api_key,
                model_name=model or "gemini-2.0-flash",
                cv_data=cv_data,
                jd_data=jd_data,
                rubric_data=rubric_data,
                base_url=base_url,
            )
        elif provider_name == "openai":
            assessment = call_openai(
                api_key=api_key,
                model_name=model or "gpt-4o-mini",
                cv_data=cv_data,
                jd_data=jd_data,
                rubric_data=rubric_data,
                base_url=base_url,
            )
        elif provider_name == "claude":
            assessment = call_claude(
                api_key=api_key,
                model_name=model or "claude-3-5-haiku-20241022",
                cv_data=cv_data,
                jd_data=jd_data,
                rubric_data=rubric_data,
                base_url=base_url,
            )
        else:
            raise ValueError(f"Nhà cung cấp không hỗ trợ: {provider_name}")

        return {
            "provider": provider_name,
            "model": model,
            "status": "SUCCESS",
            "is_mock": False,
            "assessment": assessment,
            "error": None,
        }
    except Exception as exc:
        return {
            "provider": provider_name,
            "model": model,
            "status": "ERROR",
            "is_mock": False,
            "assessment": None,
            "error": str(exc),
        }


def evaluate_all_selected(
    selected_providers: List[str],
    provider_configs: Dict[str, Dict[str, Any]],
    cv_data: Dict[str, Any],
    jd_data: Dict[str, Any],
    rubric_data: Dict[str, Any],
    use_mock: bool = False,
) -> Dict[str, Any]:
    """Đánh giá đồng thời nhiều mô hình bằng ThreadPoolExecutor."""
    results: Dict[str, Any] = {}

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(selected_providers))) as executor:
        future_map = {
            executor.submit(
                evaluate_single,
                p,
                provider_configs.get(p, {}),
                cv_data,
                jd_data,
                rubric_data,
                use_mock,
            ): p
            for p in selected_providers
        }

        for future in concurrent.futures.as_completed(future_map):
            p_name = future_map[future]
            try:
                res = future.result()
                results[p_name] = res
            except Exception as exc:
                results[p_name] = {
                    "provider": p_name,
                    "model": provider_configs.get(p_name, {}).get("model", ""),
                    "status": "ERROR",
                    "is_mock": False,
                    "assessment": None,
                    "error": str(exc),
                }

    return results


def _role_from_cv(payload: Dict[str, Any]) -> str:
    target = payload.get("candidate_profile", {}).get("target_role", "")
    if isinstance(target, dict):
        target = target.get("value", "")
    return str(target or "").strip()


def get_local_evaluation_options(
    cv_dir: Path | None = None,
    jd_dir: Path | None = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Load local extracted CVs and normalized JDs for the evaluation lab.

    Only validated-looking JSON structures are returned. File paths stay on the
    server; the browser receives the display label and parsed JSON only.
    """
    base_dir = Path(__file__).resolve().parents[2]
    cv_dir = cv_dir or base_dir / "data" / "private" / "cv" / "extracted"
    jd_dir = jd_dir or base_dir / "data" / "private" / "jd" / "normalized"
    options: Dict[str, List[Dict[str, Any]]] = {"cvs": [], "jds": []}

    cv_candidates: Dict[str, tuple[int, Dict[str, Any]]] = {}
    for path in sorted(cv_dir.rglob("*.json")) if cv_dir.exists() else []:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict) or not isinstance(payload.get("candidate_profile"), dict):
            continue
        document_id = str(payload.get("document_id") or path.stem)
        role = _role_from_cv(payload)
        option = {
            "id": path.relative_to(cv_dir).as_posix(),
            "label": f"{document_id} | {role or 'Chưa xác định vị trí'}",
            "document_id": document_id,
            "role": role,
            "data": payload,
        }
        modified_at = path.stat().st_mtime_ns
        previous = cv_candidates.get(document_id)
        if previous is None or modified_at > previous[0]:
            cv_candidates[document_id] = (modified_at, option)
    options["cvs"] = [
        candidate[1]
        for _, candidate in sorted(cv_candidates.items(), key=lambda item: item[0])
    ]

    for path in sorted(jd_dir.rglob("*.json")) if jd_dir.exists() else []:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict) or not isinstance(payload.get("must_have"), dict):
            continue
        title = str(payload.get("title") or "").strip()
        role = str(payload.get("role") or title or "Chưa xác định vị trí").strip()
        options["jds"].append({
            "id": path.relative_to(jd_dir).as_posix(),
            "label": f"{role} | {title or path.stem}",
            "title": title,
            "role": role,
            "data": payload,
        })
    return options


def get_available_samples(*, include_local: bool = True) -> Dict[str, Any]:
    """Tập hợp dữ liệu local đã chuẩn hóa, mẫu an toàn, và rubric mặc định."""
    base_dir = Path(__file__).resolve().parents[2]

    samples = {
        "cvs": {},
        "jds": {},
        "rubric": get_default_level_rubric(),
        "local_options": get_local_evaluation_options() if include_local else {"cvs": [], "jds": []},
    }

    # 1. Nạp trực tiếp mẫu chuẩn Canonical từ src/extract/schemas/
    canonical_cv = base_dir / "src" / "extract" / "schemas" / "cv.sample.json"
    if canonical_cv.exists():
        try:
            with open(canonical_cv, "r", encoding="utf-8") as f:
                samples["cvs"]["cv-canonical-qa-sample"] = json.load(f)
        except Exception:
            pass

    canonical_jd = base_dir / "src" / "extract" / "schemas" / "jd.sample.json"
    if canonical_jd.exists():
        try:
            with open(canonical_jd, "r", encoding="utf-8") as f:
                samples["jds"]["jd-canonical-qa-sample"] = json.load(f)
        except Exception:
            pass

    # 2. Nạp các file CV mẫu bổ sung từ src/scoring/examples/cv/
    cv_dir = base_dir / "src" / "scoring" / "examples" / "cv"
    if cv_dir.exists():
        for fpath in cv_dir.glob("*.json"):
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    key_name = fpath.stem
                    samples["cvs"][key_name] = json.load(f)
            except Exception:
                pass

    # 3. Mẫu JD Frontend chuẩn hóa theo đúng jd.schema.json
    if "jd-frontend-developer" not in samples["jds"]:
        samples["jds"]["jd-frontend-developer"] = {
            "schema_version": "1.0",
            "jd_id": "jd-canonical-frontend-001",
            "title": "Frontend Developer",
            "role": "Frontend Developer",
            "must_have": {
                "skills": ["Frontend Development", "Responsive Design", "UI/UX Testing"],
                "tools": ["React", "TypeScript", "JavaScript", "HTML", "CSS"],
                "min_years_experience": 1.5,
                "education": ["Bachelor"],
                "certifications": [],
                "languages": ["English"],
                "project_domains": ["Web Application", "E-commerce"],
            },
            "nice_to_have": {
                "skills": ["Component Design", "Design Systems"],
                "tools": ["Git", "Tailwind CSS"],
                "education": [],
                "certifications": [],
                "languages": [],
                "project_domains": ["Design System"],
            },
            "responsibilities": [
                "Xây dựng và tối ưu giao diện web responsive bằng React và TypeScript",
                "Phối hợp với UI/UX designer và Backend engineer triển khai API",
                "Viết kiểm thử tự động và đảm bảo chất lượng giao diện",
            ],
            "weights": {
                "skills": 0.3,
                "tools": 0.25,
                "experience": 0.2,
                "projects": 0.1,
                "education_certifications": 0.1,
                "languages": 0.05,
            },
            "scoring_rules": {
                "must_have_mode": "soft",
                "experience_scoring": "proportional",
                "empty_group_rule": "exclude_and_renormalize",
                "matching": "semantic_with_fallback",
                "evidence_source": "extracted_cv",
            },
        }

    return samples


def evaluation_result_directory() -> Path:
    base_dir = Path(__file__).resolve().parents[2]
    return Path(os.getenv(
        "CV_ANONYMIZER_EVALUATION_RESULTS_DIR",
        base_dir / "data" / "private" / "results" / "evaluation",
    ))


def _save_batch(destination: Path, batch: Dict[str, Any]) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(batch, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run_saved_evaluation_batch(
    *,
    jd_option_id: str,
    selected_providers: List[str],
    provider_configs: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Score each distinct extracted CV against one normalized local JD.

    Results contain score evidence and model metadata only. Raw PDF, CV source
    text, JD source text, and API keys are never written to the batch file.
    """
    options = get_local_evaluation_options()
    jd_option = next((item for item in options["jds"] if item["id"] == jd_option_id), None)
    if jd_option is None:
        raise ValueError("JD được chọn không còn tồn tại trong data/private/jd/normalized.")
    if not selected_providers:
        raise ValueError("Cần chọn ít nhất một mô hình để chấm batch.")

    created_at = datetime.now(timezone.utc).isoformat()
    batch_id = f"batch-{created_at[:10].replace('-', '')}-{secrets.token_hex(4)}"
    destination = evaluation_result_directory() / f"{batch_id}.json"
    jd_data = jd_option["data"]
    batch: Dict[str, Any] = {
        "batch_id": batch_id,
        "created_at": created_at,
        "status": "RUNNING",
        "jd": {
            "id": jd_option["id"],
            "jd_id": jd_data.get("jd_id"),
            "title": jd_option["title"],
            "role": jd_option["role"],
        },
        "providers": [
            {"name": provider, "model": provider_configs.get(provider, {}).get("model", "")}
            for provider in selected_providers
        ],
        "total_cv_count": len(options["cvs"]),
        "processed_cv_count": 0,
        "success_count": 0,
        "error_count": 0,
        "records": [],
    }
    _save_batch(destination, batch)
    rubric_data = get_default_level_rubric()

    for cv_option in options["cvs"]:
        results = evaluate_all_selected(
            selected_providers=selected_providers,
            provider_configs=provider_configs,
            cv_data=cv_option["data"],
            jd_data=jd_data,
            rubric_data=rubric_data,
            use_mock=False,
        )
        success = any(result.get("status") == "SUCCESS" for result in results.values())
        batch["records"].append({
            "document_id": cv_option["document_id"],
            "candidate_role": cv_option["role"],
            "results": results,
        })
        batch["processed_cv_count"] += 1
        batch["success_count"] += int(success)
        batch["error_count"] += int(not success)
        _save_batch(destination, batch)

    batch["status"] = "COMPLETED" if batch["error_count"] == 0 else "COMPLETED_WITH_ERRORS"
    _save_batch(destination, batch)
    return batch


def list_saved_evaluation_batches() -> List[Dict[str, Any]]:
    root = evaluation_result_directory()
    if not root.exists():
        return []
    summaries: List[Dict[str, Any]] = []
    for path in sorted(root.glob("batch-*.json"), reverse=True):
        try:
            batch = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        summaries.append({
            "batch_id": batch.get("batch_id"),
            "created_at": batch.get("created_at"),
            "status": batch.get("status"),
            "jd": batch.get("jd", {}),
            "total_cv_count": batch.get("total_cv_count", 0),
            "processed_cv_count": batch.get("processed_cv_count", 0),
            "success_count": batch.get("success_count", 0),
            "error_count": batch.get("error_count", 0),
        })
    return summaries


def load_saved_evaluation_batch(batch_id: str) -> Dict[str, Any]:
    safe_id = Path(batch_id).name
    if safe_id != batch_id or not re.fullmatch(r"batch-\d{8}-[a-f0-9]{8}", batch_id):
        raise ValueError("Batch ID không hợp lệ.")
    path = evaluation_result_directory() / f"{batch_id}.json"
    if not path.is_file():
        raise FileNotFoundError("Không tìm thấy batch kết quả.")
    return json.loads(path.read_text(encoding="utf-8"))
