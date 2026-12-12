from anonymize.detectors import (
    AwardDetector,
    ContextDetector,
    EducationDetector,
    HeaderContactDetector,
    HeaderLayoutContactDetector,
    HeaderLayoutNameDetector,
    OrganizationDetector,
    ProjectConfidentialityDetector,
    PublicationDetector,
    ReferenceDetector,
    RegexDetector,
    VietnameseNameDetector,
)
from anonymize.models import ExtractedBlock
from anonymize.redaction import redact


def _redact(text: str) -> str:
    hits = (
        RegexDetector().detect(text)
        + ContextDetector().detect(text)
        + HeaderContactDetector().detect(text)
        + VietnameseNameDetector().detect(text)
        + ReferenceDetector().detect(text)
        + ProjectConfidentialityDetector().detect(text)
        + OrganizationDetector().detect(text)
        + PublicationDetector().detect(text)
        + AwardDetector().detect(text)
        + EducationDetector().detect(text)
    )
    return redact(text, hits)[0]


def test_label_without_colon_natural_language_dob_gender_and_address_are_redacted():
    text = "Ngày sinh 04 July 2004\nGiới tính  Male\nĐịa chỉ  Ho Chi Minh City, Vietnam"
    redacted = _redact(text)
    assert "04 July 2004" not in redacted
    assert "Male" not in redacted
    assert "Ho Chi Minh City, Vietnam" not in redacted
    assert "[DOB]" in redacted
    assert "[GEN]" in redacted
    assert "[ADDRESS]" in redacted


def test_labelled_unspecified_gender_is_redacted():
    redacted = _redact("Giới tính: Không xác định")
    assert "Không xác định" not in redacted
    assert "[GEN]" in redacted


def test_name_next_line_and_name_with_role_are_redacted_without_role():
    text = "Họ và tên\nLê Thành Đạo\nFull name: John Smith - QA Engineer"
    redacted = _redact(text)
    assert "Lê Thành Đạo" not in redacted
    assert "John Smith" not in redacted
    assert "QA Engineer" in redacted


def test_experience_date_is_retained_but_birth_year_with_label_is_redacted():
    text = "Experience: 2022 - 2024 Software Tester\nNăm sinh: 2004"
    redacted = _redact(text)
    assert "2022 - 2024" in redacted
    assert "2004" not in redacted
    assert "[DOB]" in redacted


def test_phone_formats_id_label_and_url_are_redacted():
    text = "Mobile: (+84) 901 234 567\nPhone: 0901.234.567\nPassport No.: A12345678\nwww.example-portfolio.test/path"
    redacted = _redact(text)
    assert "901 234 567" not in redacted
    assert "0901.234.567" not in redacted
    assert "A12345678" not in redacted
    assert "www.example-portfolio.test/path" not in redacted
    assert "[+84_PHONE]" in redacted and "[NATIONAL_ID]" in redacted and "[PROFILE_URL]" in redacted


def test_company_location_without_contact_label_is_preserved():
    text = "Company location: Ho Chi Minh City\nSkills: Python, SQL"
    redacted = _redact(text)
    assert redacted == text


def test_icon_contact_header_redacts_medium_confidence_fields():
    text = (
        "SYNTHETIC PERSON\nLASTNAME\n👤\nFemale\n\n123 Example Street, Hanoi\n"
        "\nJan 04, 1997\nhttps://github.com/\nsynthetic-user/"
    )
    redacted = _redact(text)
    assert "SYNTHETIC PERSON" not in redacted
    assert "LASTNAME" not in redacted
    assert "Female" not in redacted
    assert "123 Example Street, Hanoi" not in redacted
    assert "Jan 04, 1997" not in redacted
    assert "synthetic-user" not in redacted
    assert "[FULL_NAME]" in redacted and "[GEN]" in redacted
    assert "[ADDRESS]" in redacted and "[DOB]" in redacted and "[PROFILE_URL]" in redacted


def test_font_awesome_location_arrow_marks_the_following_header_value_as_an_address():
    text = "\uf0e0\nsynthetic@example.test\n\uf124\nSynthetic City, Test Country"
    redacted = _redact(text)
    assert "Synthetic City, Test Country" not in redacted
    assert redacted.endswith("[ADDRESS]")


def test_name_before_role_is_redacted_without_removing_role():
    text = "Synthetic Name\nMANUAL TESTER / QUALITY CONTROL\nSkills: Python"
    redacted = _redact(text)
    assert "Synthetic Name" not in redacted
    assert "MANUAL TESTER / QUALITY CONTROL" in redacted


def test_objective_heading_is_not_mistaken_for_a_name_before_role_text():
    text = "OBJECTIVE\nSeeking a backend developer internship."
    redacted = _redact(text)
    assert redacted == text


def test_uppercase_name_rule_does_not_merge_a_name_with_objective_heading():
    text = "NGO VAN NINH\nOBJECTIVE\nSeeking an AI engineer internship."
    hits = HeaderContactDetector().detect(text)
    assert not any("OBJECTIVE" in text[item.start:item.end] for item in hits if item.entity_type == "PERSON_NAME")


def test_medium_size_uppercase_header_name_is_detected_without_masking_objective():
    name = ExtractedBlock(
        page=1, block_type="text", text="NGO VAN NINH", extraction_method="pdf_text",
        source_region=(64, 36, 177, 55), page_height=842, font_size=15,
    )
    objective = ExtractedBlock(
        page=1, block_type="text", text="OBJECTIVE", extraction_method="pdf_text",
        source_region=(280, 36, 348, 51), page_height=842, font_size=12,
    )
    hits = HeaderLayoutNameDetector().detect_ranges([(name, 0, len(name.text)), (objective, 12, 12 + len(objective.text))])
    assert len(hits) == 1
    assert hits[0].start == 0 and hits[0].end == len(name.text)


def test_vietnamese_section_heading_is_not_mistaken_for_a_name_before_role_text():
    text = "MỤC TIÊU NGHỀ NGHIỆP\nTìm vị trí software developer intern."
    redacted = _redact(text)
    assert redacted == text


def test_contact_field_labels_are_never_name_candidates_regardless_of_case():
    labels = [
        "NGÀY SINH", "Ngày sinh", "Giới tính", "ĐIỆN THOẠI", "Email",
        "ĐỊA CHỈ", "Website", "WEBSITE", "website:", "HỌ VÀ TÊN", "Full Name", "CCCD",
    ]
    assert all(HeaderContactDetector.is_contact_field_label(label) for label in labels)
    assert all(not HeaderContactDetector._is_name_candidate(label) for label in labels)


def test_address_label_does_not_consume_a_neighbouring_column_label_as_its_value():
    hits = ContextDetector().detect("Address\nWEBSITE\nhttps://example.test")
    assert not any(hit.entity_type == "EXACT_ADDRESS" for hit in hits)


def test_inline_name_with_role_is_redacted_without_removing_role():
    text = "Synthetic Name - MANUAL TESTER\nSkills: SQL"
    redacted = _redact(text)
    assert "Synthetic Name" not in redacted
    assert "MANUAL TESTER" in redacted


def test_compound_role_title_is_not_mistaken_for_an_inline_name():
    text = "Seeking a Full-Stack Developer internship"
    redacted = _redact(text)
    assert redacted == text


def test_uppercase_two_line_header_name_and_unlabelled_header_date_are_redacted():
    text = "SYNTHETIC PERSON\nLASTNAME\nMobile: 0901 234 567\n01/02/1999\nMANUAL TESTER"
    redacted = _redact(text)
    assert "SYNTHETIC PERSON" not in redacted
    assert "LASTNAME" not in redacted
    assert "01/02/1999" not in redacted
    assert "[FULL_NAME]" in redacted and "[DOB]" in redacted


def test_header_date_with_an_extraction_artifact_is_redacted():
    text = "SYNTHETIC PERSON\nLASTNAME\n01/11/11997\nMANUAL TESTER"
    redacted = _redact(text)
    assert "01/11/11997" not in redacted
    assert "[DOB]" in redacted


def test_social_profile_split_across_two_lines_is_redacted():
    text = "https://facebook.com/\nsynthetic.profile/"
    redacted = _redact(text)
    assert "synthetic.profile" not in redacted
    assert redacted == "[PROFILE_URL]"


def test_social_profile_wrapped_inside_its_handle_is_redacted_in_full():
    text = "https://www.facebook.com/synthetic.user\nname/"
    redacted = _redact(text)
    assert "synthetic.user" not in redacted
    assert "name/" not in redacted
    assert redacted == "[PROFILE_URL]"


def test_social_profile_does_not_consume_the_next_section_heading():
    text = "github.com/synthetic-user\nSUMMARY"
    redacted = _redact(text)
    assert redacted == "[PROFILE_URL]\nSUMMARY"


def test_name_with_interleaved_contact_fields_and_header_address_are_redacted():
    text = (
        "Synthetic Ward, Example District, Test City\n"
        "Jane Synthetic\n"
        "synthetic@example.test\n"
        "0901 234 567\n"
        "Middle Manual Tester"
    )
    redacted = _redact(text)
    assert "Synthetic Ward" not in redacted
    assert "Jane Synthetic" not in redacted
    assert "Middle Manual Tester" in redacted
    assert "[ADDRESS]" in redacted and "[FULL_NAME]" in redacted


def test_standalone_city_in_the_header_and_job_city_are_both_redacted():
    text = (
        "Synthetic Person\n"
        "Backend Developer\n"
        "Hanoi, Vietnam\n"
        "Experience\n"
        "Example Company - Hanoi"
    )
    redacted = _redact(text)
    assert "Hanoi, Vietnam" not in redacted
    assert "Example Company" not in redacted
    assert "[ORGANIZATION] - [ADDRESS]" in redacted
    assert "[ADDRESS]" in redacted


def test_city_in_a_pipe_separated_header_contact_line_is_redacted():
    text = "synthetic.person@example.test | 0901 234 567 | Hanoi, Vietnam"
    redacted = _redact(text)
    assert "synthetic.person@example.test" not in redacted
    assert "0901 234 567" not in redacted
    assert "Hanoi, Vietnam" not in redacted
    assert "[EMAIL]" in redacted and "[+84_PHONE]" in redacted and "[ADDRESS]" in redacted


def test_summary_paragraph_is_not_mistaken_for_an_unlabelled_header_address():
    text = (
        "Synthetic Person - Manual Tester\n"
        "Final-year student with skills in testing methodology, SQL, and API testing. "
        "Seeking a Manual Tester position.\n"
        "Skills: Python"
    )
    hits = HeaderContactDetector().detect(text)
    assert not any(item.entity_type == "EXACT_ADDRESS" for item in hits)


def test_all_caps_project_heading_is_not_mistaken_for_a_name_near_a_role():
    text = "FEATURED TESTING PROJECT\nPRODUCT MANAGEMENT SYSTEM\nRole: Manual Tester"
    hits = HeaderContactDetector().detect(text)
    assert not any(item.entity_type == "PERSON_NAME" for item in hits)


def test_all_caps_name_at_the_start_of_a_header_is_redacted_before_its_role():
    text = "SYNTHETIC PERSON NAME\nFullstack Developer\nPROFILE"
    hits = HeaderContactDetector().detect(text)
    assert any(item.entity_type == "PERSON_NAME" for item in hits)


def test_large_multiline_header_block_redacts_only_its_first_name_line():
    text = "PHAN VIỆT TUẤN\nThực tập sinh Backend Node.js"
    block = ExtractedBlock(
        page=1, block_type="text", text=text, extraction_method="pdf_text",
        source_region=(32, 39, 245, 79), page_height=842, font_size=24,
    )
    findings = HeaderLayoutNameDetector().detect_ranges([(block, 0, len(text))])
    assert len(findings) == 1
    assert text[findings[0].start:findings[0].end] == "PHAN VIỆT TUẤN"


def test_large_header_name_split_across_two_uppercase_lines_is_redacted_in_full():
    text = "TRAN HUONG\nQUYNH"
    block = ExtractedBlock(
        page=1, block_type="text", text=text, extraction_method="pdf_text",
        source_region=(164, 29, 310, 90), page_height=842, font_size=22,
    )
    findings = HeaderLayoutNameDetector().detect_ranges([(block, 0, len(text))])
    assert len(findings) == 1
    assert text[findings[0].start:findings[0].end] == text


def test_vietnamese_name_pattern_detects_names_and_skips_street_contexts():
    text = "Nguyễn Thị Minh Anh\nĐường Trần Hưng Đạo, Quận 1\nLÊ NA"
    hits = VietnameseNameDetector().detect(text)
    values = [text[item.start:item.end] for item in hits]
    assert "Nguyễn Thị Minh Anh" in values
    assert "LÊ NA" in values
    assert not any("Trần Hưng Đạo" in value for value in values)


def test_vietnamese_name_pattern_does_not_consume_a_role_on_the_next_line():
    text = "PHAN VIỆT TUẤN\nThực tập sinh Backend"
    hits = VietnameseNameDetector().detect(text)
    assert [text[item.start:item.end] for item in hits] == ["PHAN VIỆT TUẤN"]


def test_vietnamese_name_pattern_does_not_treat_lowercase_prose_as_a_name():
    assert not VietnameseNameDetector().detect("Lưu đệm Redis để tăng tốc")


def test_reference_section_redacts_an_unaccented_vietnamese_referee_name():
    text = "References\nMr. Doan Nguyen Duc Anh\nSotatek Test Leader\nPhone: 090 223 8195"
    hits = ReferenceDetector().detect(text)
    assert len(hits) == 1
    assert text[hits[0].start:hits[0].end] == "Mr. Doan Nguyen Duc Anh"


def test_reference_detector_stops_when_the_next_cv_section_begins():
    text = "References\nMr. Doan Nguyen Duc Anh\nSkills\nJohn Smith"
    hits = ReferenceDetector().detect(text)
    assert [text[item.start:item.end] for item in hits] == ["Mr. Doan Nguyen Duc Anh"]


def test_large_uppercase_name_in_first_page_header_is_detected_from_layout():
    block = ExtractedBlock(
        page=1,
        block_type="text",
        text="SYNTHETIC PERSON NAME",
        extraction_method="pdf_text",
        source_region=(40, 35, 260, 65),
        page_height=842,
        font_size=24,
    )
    findings = HeaderLayoutNameDetector().detect_ranges([(block, 0, len(block.text))])
    assert len(findings) == 1
    assert findings[0].entity_type == "PERSON_NAME"
    assert findings[0].source == "header_layout_name"


def test_wrapped_header_title_redacts_only_the_name_from_layout():
    text = "SYNTHETIC PERSON NAME - MANUAL\nTESTER"
    block = ExtractedBlock(
        page=1,
        block_type="text",
        text=text,
        extraction_method="pdf_text",
        source_region=(40, 35, 420, 90),
        page_height=842,
        font_size=24,
    )
    findings = HeaderLayoutNameDetector().detect_ranges([(block, 0, len(text))])
    assert len(findings) == 1
    assert findings[0].entity_type == "PERSON_NAME"
    assert text[findings[0].start:findings[0].end] == "SYNTHETIC PERSON NAME"


def test_header_address_value_in_a_separate_column_block_is_detected():
    label = ExtractedBlock(
        page=1, block_type="text", text="ĐỊA CHỈ", extraction_method="pdf_text",
        source_region=(210, 200, 270, 214), page_height=842, font_size=11,
    )
    value = ExtractedBlock(
        page=1, block_type="text", text="Synthetic Street, Test City", extraction_method="pdf_text",
        source_region=(210, 222, 370, 236), page_height=842, font_size=11,
    )
    findings = HeaderLayoutContactDetector().detect_ranges([(label, 0, len(label.text)), (value, 9, 9 + len(value.text))])
    assert len(findings) == 1
    assert findings[0].entity_type == "EXACT_ADDRESS"
    assert findings[0].start == 9 and findings[0].end == 9 + len(value.text)


def test_header_layout_redacts_a_city_without_an_address_label():
    city = ExtractedBlock(
        page=1,
        block_type="text",
        text="Ho Chi Minh City, Vietnam",
        extraction_method="pdf_text",
        source_region=(360, 52, 510, 66),
        page_height=842,
        font_size=10,
    )
    findings = HeaderLayoutContactDetector().detect_ranges([(city, 0, len(city.text))])
    assert len(findings) == 1
    assert findings[0].entity_type == "EXACT_ADDRESS"
    assert findings[0].source == "header_layout_city"


def test_header_layout_redacts_a_city_in_a_lower_contact_sidebar():
    city = ExtractedBlock(
        page=1,
        block_type="text",
        text="TP. Ho Chi Minh",
        extraction_method="pdf_text",
        source_region=(36, 360, 150, 374),
        page_height=842,
        font_size=10,
    )
    findings = HeaderLayoutContactDetector().detect_ranges([(city, 0, len(city.text))])
    assert len(findings) == 1
    assert findings[0].entity_type == "EXACT_ADDRESS"


def test_high_privacy_redacts_school_and_education_period_but_keeps_degree():
    text = "Education\nBachelor of Information Technology\nExample University\n2018 - 2022"
    hits = EducationDetector().detect(text)
    redacted, _ = redact(text, hits, high_privacy=True)
    assert "Example University" not in redacted
    assert "2018 - 2022" not in redacted
    assert "Bachelor of Information Technology" in redacted
    assert "[SCHOOL]" in redacted and "[EDUCATION_PERIOD]" in redacted


def test_balanced_policy_keeps_indirect_education_identifiers():
    text = "Education\nExample University\n2018 - 2022"
    redacted, _ = redact(text, EducationDetector().detect(text), high_privacy=False)
    assert "Example University" not in redacted
    assert "[SCHOOL]" in redacted
    assert "2018 - 2022" in redacted


def test_social_handles_without_url_are_detected_and_redacted():
    text = (
        "GitHub: dao-le\n"
        "LinkedIn: in/dao-le\n"
        "GitLab: daole-tester\n"
        "Facebook: dao.le.99\n"
        "Telegram: @daole_tg\n"
        "Skype: live:daole_skype\n"
        "Twitter @daole_x"
    )
    redacted = _redact(text)
    assert "dao-le" not in redacted
    assert "in/dao-le" not in redacted
    assert "daole-tester" not in redacted
    assert "dao.le.99" not in redacted
    assert "@daole_tg" not in redacted
    assert "live:daole_skype" not in redacted
    assert "@daole_x" not in redacted
    assert redacted.count("[PROFILE_URL]") == 7


def test_pipe_separated_social_handles_in_contact_line_are_redacted():
    text = "Email: candidate@example.test | Phone: 0901 234 567 | GitHub: dao-le | LinkedIn: in/dao-le"
    redacted = _redact(text)
    assert "candidate@example.test" not in redacted
    assert "0901 234 567" not in redacted
    assert "dao-le" not in redacted
    assert "in/dao-le" not in redacted
    assert "[EMAIL]" in redacted and "[+84_PHONE]" in redacted
    assert redacted.count("[PROFILE_URL]") == 2


def test_two_line_social_handle_is_redacted():
    text = "GitHub:\ndao-le\nLinkedIn:\nin/dao-le"
    redacted = _redact(text)
    assert "dao-le" not in redacted
    assert "in/dao-le" not in redacted
    assert redacted.count("[PROFILE_URL]") == 2


def test_social_tools_in_skills_or_actions_are_not_mistaken_for_handles():
    text = (
        "Skills: Git, GitHub, GitLab, Docker, Python\n"
        "CI/CD: GitHub Actions, Workflows\n"
        "Experience\n"
        "Software Engineer at GitHub - 2022 to 2024"
    )
    redacted = _redact(text)
    assert "GitHub" in redacted
    assert "GitLab" in redacted
    assert "GitHub Actions" in redacted
    assert "[PROFILE_URL]" not in redacted


def test_client_and_partner_names_are_redacted_with_client_placeholder():
    text = (
        "Project: Payment Gateway\n"
        "Client: Techcombank | Team size: 5\n"
        "Khách hàng: VinFast\n"
        "Partner: Shopee Pte Ltd\n"
        "Dự án cho khách hàng Sacombank\n"
        "Client:\n"
        "Vietcombank"
    )
    redacted = _redact(text)
    assert "Techcombank" not in redacted
    assert "VinFast" not in redacted
    assert "Shopee Pte Ltd" not in redacted
    assert "Sacombank" not in redacted
    assert "Vietcombank" not in redacted
    assert "Team size: 5" in redacted
    assert redacted.count("[CLIENT]") == 5


def test_internal_project_codenames_are_redacted_with_codename_placeholder():
    text = (
        "Project Codename: Phoenix\n"
        "Codename: Titan Core\n"
        "Mã dự án: PRJ-2024-X\n"
        "Dự án nội bộ: Chim Lạc\n"
        "Project: Pegasus"
    )
    redacted = _redact(text)
    assert "Phoenix" not in redacted
    assert "Titan Core" not in redacted
    assert "PRJ-2024-X" not in redacted
    assert "Chim Lạc" not in redacted
    assert "Pegasus" not in redacted
    assert redacted.count("[CODENAME]") == 5


def test_generic_project_descriptions_are_preserved_for_scoring():
    text = (
        "Project: E-commerce Website\n"
        "Dự án: Hệ thống quản lý bán hàng\n"
        "Project: Mobile Banking Application\n"
        "Dự án: Ứng dụng khám chữa bệnh từ xa"
    )
    redacted = _redact(text)
    assert "E-commerce Website" in redacted
    assert "Hệ thống quản lý bán hàng" in redacted
    assert "Mobile Banking Application" in redacted
    assert "Ứng dụng khám chữa bệnh từ xa" in redacted
    assert "[CODENAME]" not in redacted


def test_company_names_are_redacted_with_organization_placeholder():
    text = (
        "Company: Acme Tech | Role: QA Engineer\n"
        "Công ty: Shopee | Chức danh: Manual Tester\n"
        "Employer: Viettel Solutions\n"
        "Làm việc tại FPT Software\n"
        "Worked at Nexus Technologies LLC\n"
        "Công ty Cổ phần VNG\n"
        "Company:\n"
        "VNG Corporation"
    )
    redacted = _redact(text)
    assert "Acme Tech" not in redacted
    assert "Shopee" not in redacted
    assert "Viettel Solutions" not in redacted
    assert "FPT Software" not in redacted
    assert "Nexus Technologies LLC" not in redacted
    assert "Công ty Cổ phần VNG" not in redacted
    assert "VNG Corporation" not in redacted
    assert "QA Engineer" in redacted
    assert "Manual Tester" in redacted
    assert redacted.count("[ORGANIZATION]") == 7


def test_school_acronyms_and_labels_are_redacted_while_degrees_are_preserved():
    text = (
        "Education\n"
        "Trường Đại học Bách Khoa Hà Nội - Cử nhân Công nghệ thông tin\n"
        "HUST (2020 - 2024) | GPA: 3.6/4.0\n"
        "ĐH FPT - Kỹ sư Kỹ thuật phần mềm\n"
        "School: Stanford University | Major: Computer Science"
    )
    hits = EducationDetector().detect(text)
    redacted, _ = redact(text, hits, high_privacy=True)
    assert "Trường Đại học Bách Khoa Hà Nội" not in redacted
    assert "HUST" not in redacted
    assert "ĐH FPT" not in redacted
    assert "Stanford University" not in redacted
    assert "Cử nhân Công nghệ thông tin" in redacted
    assert "Kỹ sư Kỹ thuật phần mềm" in redacted
    assert "GPA: 3.6/4.0" in redacted
    assert "Computer Science" in redacted
    assert "[SCHOOL]" in redacted


def test_scientific_publications_patents_and_dois_are_redacted():
    text = (
        "Publications\n"
        '- Dao Le, Nguyen Van A. "Deep Learning for Automated Screening". IEEE Access, 2024.\n'
        "- Paper: Empirical Study on Privacy-Preserving Recruitment | Role: First Author\n"
        "- Patent: Automated Document Anonymizer, No: US-2024-9988\n"
        "Research Article: https://doi.org/10.1109/ACCESS.2024.1234567\n"
        "Skills: Python, Machine Learning"
    )
    redacted = _redact(text)
    assert "Deep Learning for Automated Screening" not in redacted
    assert "Empirical Study on Privacy-Preserving Recruitment" not in redacted
    assert "US-2024-9988" not in redacted
    assert "10.1109/ACCESS.2024.1234567" not in redacted
    assert "IEEE Access" not in redacted
    assert "2024" not in redacted
    assert "First Author" not in redacted
    assert "Skills: Python, Machine Learning" in redacted
    assert "Có công bố khoa học về mô hình học máy" in redacted
    assert "Có nghiên cứu khoa học về xử lý CV và tuyển dụng" in redacted
    assert redacted.count("Có công bố khoa học") == 2
    assert redacted.count("Có nghiên cứu khoa học") == 2


def test_awards_section_and_unique_honors_keep_only_broad_award_types():
    text = (
        "Honors & Awards\n"
        "- Giải Nhất - Olympic Tin học Sinh viên Trường Đại học Bách Khoa\n"
        "- First Prize in National AI Hackathon 2023\n"
        "- Top 3 Tech Challenge 2022\n"
        "- Học bổng tài năng Vingroup 2022\n"
        "Thủ khoa Đại học Bách Khoa năm 2023\n"
        "Skills: Python, PyTorch"
    )
    redacted = _redact(text)
    for forbidden in (
        "Giải Nhất",
        "Olympic Tin học",
        "Đại học Bách Khoa",
        "First Prize",
        "National AI Hackathon",
        "Top 3 Tech Challenge",
        "Học bổng tài năng",
        "Vingroup",
        "Thủ khoa",
        "2023",
        "2022",
    ):
        assert forbidden not in redacted
    assert "Có giải thưởng trong cuộc thi lập trình" in redacted
    assert "Có học bổng" in redacted
    assert redacted.count("Có giải thưởng") == 2
    assert "Skills: Python, PyTorch" in redacted


def test_vietnamese_education_history_redacts_school_while_retaining_degree_and_gpa():
    text = (
        "Quá trình học tập\n"
        "• 2013 – 2017: Cử nhân Hệ thống Thông tin — ĐH Kinh tế TP.HCM, GPA 3.2/4.0.\n"
        "• 2019: Chứng chỉ CBAP (Certified Business Analysis Professional) — IIBA."
    )
    hits = EducationDetector().detect(text)
    redacted, counts = redact(text, hits)
    assert "ĐH Kinh tế TP.HCM" not in redacted
    assert "[SCHOOL]" in redacted
    assert "Cử nhân Hệ thống Thông tin" in redacted
    assert "GPA 3.2/4.0" in redacted
    assert "Chứng chỉ CBAP" in redacted
    assert "IIBA" in redacted


def test_university_long_names_and_acronyms_redacted_while_gpa_and_qa_preserved():
    text = (
        "HỌC VẤN\n"
        "07/2022 - Hiện tại | Dự kiến tốt nghiệp: Đầu năm 2027\n"
        "Trường Đại học Công nghiệp TP. Hồ Chí Minh (IUH)\n"
        "Chuyên ngành: Cử nhân Khoa học Máy tính\n"
        "Điểm trung bình (GPA): 3.35 / 4.0 (8.1 / 10.0)\n"
        "MỤC TIÊU NGHỀ NGHIỆP\n"
        "Đam mê lĩnh vực đảm bảo chất lượng phần mềm (QA) và kiểm thử (UAT)."
    )
    hits = EducationDetector().detect(text)
    redacted, counts = redact(text, hits)
    assert "Trường Đại học Công nghiệp TP. Hồ Chí Minh (IUH)" not in redacted
    assert "IUH" not in redacted
    assert "Hồ Chí Minh" not in redacted
    assert "[SCHOOL]" in redacted
    assert "Chuyên ngành: Cử nhân Khoa học Máy tính" in redacted
    assert "Điểm trung bình (GPA): 3.35 / 4.0 (8.1 / 10.0)" in redacted
    assert "(QA)" in text and "(QA)" in redacted
    assert "(UAT)" in text and "(UAT)" in redacted


def test_english_university_compounds_and_hyphenated_codes():
    text = (
        "EDUCATION\n"
        "Ho Chi Minh City University of Technology and Engineering (HCM-UTE)\n"
        "Industrial University of Ho Chi Minh City\n"
        "Mã trường: IUH\n"
        "GPA: 3.3/4.00"
    )
    hits = EducationDetector().detect(text)
    redacted, counts = redact(text, hits)
    assert "Ho Chi Minh City University of Technology and Engineering (HCM-UTE)" not in redacted
    assert "HCM-UTE" not in redacted
    assert "Industrial University of Ho Chi Minh City" not in redacted
    assert "IUH" not in redacted
    assert "GPA: 3.3/4.00" in redacted


def test_cv_section_headings_and_experience_roles_with_companies():
    text = (
        "Professional Summary\n"
        "Senior AI/ML engineer with 7 years of experience shipping machine learning systems.\n"
        "Technical Skills\n"
        "Languages & Frameworks: Python, PyTorch\n"
        "Professional Experience\n"
        "Senior AI/ML Engineer — Saigon Digital Labs\n"
        "06/2022 – Present | Ho Chi Minh City\n"
        "- Fine-tuned transformer models achieving 92% F1 on in-house customer-support benchmarks.\n"
        "Machine Learning Engineer — VietCloud Services\n"
        "03/2020 – 05/2022 | Hanoi\n"
    )
    redacted = _redact(text)
    # Headings must be preserved, not converted to [FULL_NAME]
    assert "Professional Summary" in redacted
    assert "Professional Experience" in redacted
    assert "Technical Skills" in redacted
    assert "[FULL_NAME]" not in redacted

    # Companies must be redacted with [ORGANIZATION]
    assert "Saigon Digital Labs" not in redacted
    assert "VietCloud Services" not in redacted
    assert "[ORGANIZATION]" in redacted

    # Hyphenated word 'customer-support' must not be converted to [CLIENT]
    assert "customer-support" in redacted
    assert "[CLIENT]" not in redacted


def test_header_job_title_is_preserved_while_name_is_redacted():
    text = (
        "Hoang Thi Lan\n"
        "QA Automation Engineer\n"
        "thi.lan.qa@example.com · 0913456789 · Ho Chi Minh City\n"
        "Summary\n"
        "QA automation engineer with 4 years of experience.\n"
    )
    redacted = _redact(text)
    assert "Hoang Thi Lan" not in redacted
    assert "[FULL_NAME]" in redacted
    assert "QA Automation Engineer" in redacted
    assert redacted.count("[FULL_NAME]") == 1
    assert "thi.lan.qa@example.com" not in redacted
    assert "0913456789" not in redacted
    assert "Ho Chi Minh City" not in redacted


def test_header_name_with_role_separator_is_redacted_as_full_name():
    text = (
        "LE TIEN TIEN - MANUAL TESTER\n"
        "tien.le@example.com | 0987654321\n"
        "Summary\n"
        "Manual tester with experience in web and mobile testing.\n"
        "Experience\n"
        "FPT Software - Software Tester\n"
        "Projects\n"
        "Banking app for Shinhan Bank\n"
    )
    redacted = _redact(text)
    assert "LE TIEN TIEN" not in redacted
    assert "[FULL_NAME] - MANUAL TESTER" in redacted
    assert "[ORGANIZATION] - MANUAL TESTER" not in redacted
    assert "MANUAL TESTER" in redacted
    assert "[ORGANIZATION] - Software Tester" in redacted


def test_pipe_separated_contact_with_administrative_address_is_redacted():
    text = (
        "NGUYEN VAN HUNG\n"
        "Backend Developer (Python/Django)\n"
        "0903 456 789  |  nguyen.van.hung@example.com  |  Quận Bình Thạnh, TP. Hồ Chí Minh\n"
        "linkedin.com/in/nguyenvanhung-dev\n"
        "Mục tiêu nghề nghiệp\n"
        "Backend developer với 5 năm kinh nghiệm.\n"
    )
    redacted = _redact(text)
    assert "Quận Bình Thạnh, TP. Hồ Chí Minh" not in redacted
    assert "nguyen.van.hung@example.com" not in redacted
    assert "0903 456 789" not in redacted
    assert "[ADDRESS]" in redacted
    assert "[EMAIL]" in redacted
    assert "[+84_PHONE]" in redacted
    assert "Backend Developer (Python/Django)" in redacted


def test_contact_sidebar_without_label_redacts_city_and_neighbor_address():
    text = (
        "TRAN THI NGOC ANH\n"
        "PROFILE\n"
        "UI/UX Designer with 4+ years of experience.\n"
        "UI/UX Designer\n"
        "CONTACT\n"
        "•\n"
        "tran.ngoc.anh@example.com\n"
        "•\n"
        "0912 345 678\n"
        "•\n"
        "Ho Chi Minh City\n"
        "•\n"
        "behance.net/anhdesign\n"
        "EXPERIENCE\n"
        "UI/UX Designer | NovaTech Vietnam\n"
    )
    redacted = _redact(text)
    assert "Ho Chi Minh City" not in redacted
    assert "tran.ngoc.anh@example.com" not in redacted
    assert "0912 345 678" not in redacted
    assert "behance.net/anhdesign" not in redacted
    assert "[ADDRESS]" in redacted
    assert "[EMAIL]" in redacted
    assert "[+84_PHONE]" in redacted
    assert "[PROFILE_URL]" in redacted


def test_resolve_spans_priority_inversion_direct_pii_wins_when_indirect_starts_earlier():
    from anonymize.models import Detection
    from anonymize.redaction import resolve_spans

    # Organization starts at 0, Name starts at 3 and is nested/overlapping
    org = Detection(start=0, end=20, entity_type="ORGANIZATION", confidence=0.95, source="test")
    name = Detection(start=3, end=18, entity_type="PERSON_NAME", confidence=0.80, source="test")

    resolved = resolve_spans([org, name])
    assert len(resolved) == 1
    assert resolved[0].entity_type == "PERSON_NAME"


def test_resolve_spans_combo_policy_school_and_city():
    from anonymize.models import Detection
    from anonymize.policy import Policy
    from anonymize.redaction import resolve_spans

    # "Đại học Quốc gia TP. Hồ Chí Minh": School spans 0..32, City spans 17..32
    school = Detection(start=0, end=32, entity_type="SCHOOL", confidence=0.95, source="test")
    city = Detection(start=17, end=32, entity_type="LOCATION", confidence=0.90, source="test")

    # Combo 1: redact_school=False, redact_city=True -> city is preserved for redaction
    policy_open_school = Policy(redact_school=False, redact_city=True)
    kept_open_school = resolve_spans([school, city], policy=policy_open_school)
    assert len(kept_open_school) == 1
    assert kept_open_school[0].entity_type == "LOCATION"

    # Combo 2: redact_school=True, redact_city=True -> school supersedes nested city span
    policy_redact_school = Policy(redact_school=True, redact_city=True)
    kept_redact_school = resolve_spans([school, city], policy=policy_redact_school)
    assert len(kept_redact_school) == 1
    assert kept_redact_school[0].entity_type == "SCHOOL"


def test_school_acronym_supersedes_sub_address_without_fragmentation():
    text = "Sinh viên năm 4 ngành Công nghệ Thông tin tại HCM-UTE (GPA: 3.3/4.0)"
    redacted = _redact(text)
    assert "HCM-UTE" not in redacted
    assert "-UTE" not in redacted
    assert "[SCHOOL]" in redacted
    assert "[ADDRESS]" not in redacted


def test_vietnamese_unaccented_names_are_redacted():
    text = (
        "Reference: Mr. Nguyen Van Hung - Engineering Manager\n"
        "Contact: Mr. Tran Thi Ngoc Anh\n"
        "Mentored by Do Van Binh.\n"
    )
    redacted = _redact(text)
    assert "Nguyen Van Hung" not in redacted
    assert "Tran Thi Ngoc Anh" not in redacted
    assert "Do Van Binh" not in redacted
    assert "[FULL_NAME]" in redacted


def test_dev_portfolio_url_is_redacted():
    text = "Portfolio: anhdesign.dev | Website: hungnguyen.me"
    redacted = _redact(text)
    assert "anhdesign.dev" not in redacted
    assert "hungnguyen.me" not in redacted
    assert "[PROFILE_URL]" in redacted


def test_company_and_internal_system_domains_are_redacted_as_organization():
    text = (
        "04/2023 - 11/2023: DTS Group\n"
        "mis.dts.com.vn (Tester cum BA support)\n"
        "Company portal: portal.dts.com.vn | Website: https://dts.com.vn\n"
        "Contact: hr@dts.com.vn\n"
    )
    redacted = _redact(text)
    assert "mis.dts.com.vn" not in redacted
    assert "portal.dts.com.vn" not in redacted
    assert "https://dts.com.vn" not in redacted
    assert "hr@dts.com.vn" not in redacted
    assert "[ORGANIZATION] (Tester cum BA support)" in redacted
    assert "Company portal: [ORGANIZATION] | Website: [ORGANIZATION]" in redacted
    assert "Contact: [EMAIL]" in redacted


def test_public_tech_and_documentation_domains_are_preserved():
    text = (
        "Documentation: python.org and https://python.org\n"
        "Skills: react.dev, docker.com, w3schools.com/sql, socket.io\n"
    )
    redacted = _redact(text)
    assert "python.org" in redacted
    assert "https://python.org" in redacted
    assert "react.dev" in redacted
    assert "docker.com" in redacted
    assert "w3schools.com/sql" in redacted
    assert "socket.io" in redacted
    assert "[PROFILE_URL]" not in redacted
    assert "[ORGANIZATION]" not in redacted


def test_vietnam_provinces_are_not_mistaken_for_person_names():
    text = (
        "Nơi sinh: Thái Bình\n"
        "Quê quán: Nam Định\n"
        "Hometown: Hải Dương\n"
        "Họ và tên: Thái Bình Dương\n"
    )
    redacted = _redact(text)
    assert "Thái Bình" not in redacted
    assert "Nam Định" not in redacted
    assert "Hải Dương" not in redacted
    assert "Thái Bình Dương" not in redacted
    assert "Nơi sinh: [ADDRESS]" in redacted
    assert "Quê quán: [ADDRESS]" in redacted
    assert "Hometown: [ADDRESS]" in redacted
    assert "Họ và tên: [FULL_NAME]" in redacted


def test_marital_status_is_redacted():
    text = (
        "Tình trạng hôn nhân: Độc thân\n"
        "Marital status: Single\n"
    )
    redacted = _redact(text)
    assert "Độc thân" not in redacted
    assert "Single" not in redacted
    assert "Tình trạng hôn nhân: [MARITAL_STATUS]" in redacted
    assert "Marital status: [MARITAL_STATUS]" in redacted


def test_date_company_separator_and_multiline_experience_are_redacted():
    text = (
        "KINH NGHIỆM LÀM VIỆC\n"
        "04/2023 - 11/2023: DTS Group\n"
        "Manual Tester\n"
        "01/2022 - 03/2023: VNG\n"
        "QA Engineer\n"
        "FPT Software\n"
        "2020 - 2021\n"
        "Software Engineer\n"
    )
    redacted = _redact(text)
    assert "DTS Group" not in redacted
    assert "VNG" not in redacted
    assert "FPT Software" not in redacted
    assert "04/2023 - 11/2023: [ORGANIZATION]" in redacted
    assert "01/2022 - 03/2023: [ORGANIZATION]" in redacted
    assert "[ORGANIZATION]\n2020 - 2021\nSoftware Engineer" in redacted


def test_awards_section_does_not_leak_into_work_experience_bullets():
    text = (
        "HONORS & AWARDS\n"
        "Best performance QC by Quarter 3, by QC department.\n"
        "CSTEC VIETNAM\n"
        "Manual Tester - QC\n"
        "May 2024 - March 2025\n"
        "• Project: Highland Internal Barista - Internal Mobile application.\n"
        "• Project description: The Highland Internal Barista is a mobile application\n"
        "• Team size: 7 members.\n"
        "Main responsibilities:\n"
        "• Work as a Manual Tester for Vietnamese customer Agile ODC-project.\n"
        "• Adhere to the Test Plan to clarify the system requirements.\n"
        "• Create, update, review, and execute test cases to ensure product quality.\n"
    )
    redacted = _redact(text)
    assert "Best performance QC" not in redacted
    assert redacted.count("Có giải thưởng") == 1
    assert "[ORGANIZATION]" in redacted
    assert "Highland Internal Barista" in redacted
    assert "Main responsibilities:" in redacted
    assert "Manual Tester" in redacted


def test_technical_college_with_historical_name_is_redacted_as_school_not_person_name():
    text = (
        "HỌC VẤN\n"
        "Cao đẳng Công nghệ Thông tin — Trường CĐ Kỹ thuật Cao Thắng (2015 – 2018)."
    )
    redacted = _redact(text)
    assert "[FULL_NAME]" not in redacted
    assert "Trường CĐ Kỹ thuật Cao Thắng" not in redacted
    assert "Cao Thắng" not in redacted
    assert "[SCHOOL]" in redacted
    assert "Cao đẳng Công nghệ Thông tin" in redacted


def test_unaccented_company_name_is_redacted_as_organization():
    text = (
        "Professional Experience\n"
        "Data Scientist — Cong ty Co phan Cong nghe Sao Mai\n"
        "07/2018 - 02/2020 | Hanoi"
    )
    redacted = _redact(text)
    assert "Cong ty Co phan Cong nghe Sao Mai" not in redacted
    assert "[ORGANIZATION]" in redacted
    assert "Data Scientist" in redacted
    assert "Hanoi" not in redacted
    assert "[ADDRESS]" in redacted


def test_experience_and_education_cities_are_redacted_as_address_not_organization():
    text = (
        "Professional Experience\n"
        "Full-stack Developer — Tech Corp\n"
        "04/2021 - Present | Da Nang\n"
        "Backend Developer — Data Labs\n"
        "09/2019 - 03/2021 | Ho Chi Minh City\n"
        "Education\n"
        "B.Sc. Software Engineering — Stanford University, Da Nang, 2015 - 2019"
    )
    redacted = _redact(text)
    assert "Da Nang" not in redacted
    assert "Ho Chi Minh City" not in redacted
    assert "04/2021 - Present | [ADDRESS]" in redacted
    assert "09/2019 - 03/2021 | [ADDRESS]" in redacted
    assert "[ORGANIZATION]" in redacted
    assert "[SCHOOL]" in redacted


def test_five_word_vietnamese_names_are_fully_redacted():
    text1 = "NGUYỄN THỊ HOÀNG YẾN NHI\nManual Tester\n0901234567"
    redacted1 = _redact(text1)
    assert "NGUYỄN THỊ HOÀNG YẾN NHI" not in redacted1
    assert "NHI" not in redacted1
    assert "[FULL_NAME]\nManual Tester" in redacted1

    text2 = "Trần Lê Hoàng Kim Cương\nQA Engineer\n0901234567"
    redacted2 = _redact(text2)
    assert "Trần Lê Hoàng Kim Cương" not in redacted2
    assert "Cương" not in redacted2
    assert "[FULL_NAME]\nQA Engineer" in redacted2


def test_phone_with_complex_country_code_and_zero_is_fully_redacted():
    text = (
        "Candidate Name\n"
        "Phone 1: (+84) 0901 234 567\n"
        "Phone 2: +84 (0) 901 234 567\n"
        "Phone 3: (+84) 901 234 567"
    )
    redacted = _redact(text)
    assert "(+84)" not in redacted
    assert "+84 (" not in redacted
    assert "901 234 567" not in redacted
    assert "Phone 1: [+84_PHONE]" in redacted
    assert "Phone 2: [+84_PHONE]" in redacted
    assert "Phone 3: [+84_PHONE]" in redacted


def test_vietnam_phone_placeholder_is_plus_84_and_intl_is_phone():
    text = (
        "Candidate Contact\n"
        "VN Mobile: 0912 345 678\n"
        "VN Code: +84 901 234 567\n"
        "Contact: +123-456-7890\n"
        "Phone: +1 (555) 123-4567"
    )
    redacted = _redact(text)
    assert "0912 345 678" not in redacted
    assert "+84 901 234 567" not in redacted
    assert "+123-456-7890" not in redacted
    assert "+1 (555) 123-4567" not in redacted
    assert "VN Mobile: [+84_PHONE]" in redacted
    assert "VN Code: [+84_PHONE]" in redacted
    assert "Contact: [PHONE]" in redacted
    assert "Phone: [PHONE]" in redacted


def test_contact_header_with_icon_garbage_gender_and_dob_are_redacted():
    text = (
        "Lê Tiên Tiến\n"
        "MANUAL TESTER/QUALITY CONTROL\n"
        "& Male\n"
        "f§ Jan 04, 1997\n"
        "035.548.9780\n"
        "letientientien1997@gmail.com\n"
        "9 Gia Lam, Hanoi, Vietnam"
    )
    redacted = _redact(text)
    assert "Male" not in redacted
    assert "Jan 04, 1997" not in redacted
    assert "Lê Tiên Tiến" not in redacted
    assert "035.548.9780" not in redacted
    assert "[GEN]" in redacted
    assert "[DOB]" in redacted
    assert "MANUAL TESTER/QUALITY CONTROL" in redacted


def test_split_multiline_vietnamese_name_is_fully_redacted():
    text = (
        "TRAN HUONG\n"
        "QUYNH\n"
        "MANUAL TESTER\n"
        "Email: quynh@example.com"
    )
    redacted = _redact(text)
    assert "TRAN HUONG" not in redacted
    assert "QUYNH" not in redacted
    assert "[FULL_NAME]" in redacted
    assert "MANUAL TESTER" in redacted


def test_ocr_single_line_header_separates_vietnamese_name_from_job_role():
    text = "PHAM THI DUNG Quality Control Date of birth: August 3, 2000"
    redacted = _redact(text)
    assert "PHAM THI DUNG" not in redacted
    assert "[FULL_NAME]" in redacted
    assert "Quality Control" in redacted


def test_ocr_single_line_header_separates_vietnamese_name_from_objective():
    text = "NGO VAN NINH OBJECTIVE AI ENGINEER INTERN"
    redacted = _redact(text)
    assert "NGO VAN NINH" not in redacted
    assert "[FULL_NAME]" in redacted
    assert "OBJECTIVE" in redacted
    assert "AI ENGINEER INTERN" in redacted


def test_vietnamese_name_pattern_does_not_mask_street_names_with_english_suffix():
    text = "Address: Luu Huu Phuoc St., Hanoi, Vietnam\nLe Duc Tho Street, Ward 15"
    hits = VietnameseNameDetector().detect(text)
    assert not any(item.entity_type == "PERSON_NAME" for item in hits)


def test_address_with_leading_icons_or_ocr_typo():
    text = "emailcuadao@gmail.com 4 Ho Chi Minh City, Vietnam\nSkills: Python"
    redacted = _redact(text)
    assert "Ho Chi Minh City, Vietnam" not in redacted
    assert "[ADDRESS]" in redacted

    text_typo = "Phone: +84334072027 © to Chiminh city, Vietnam\nSkills: Python"
    redacted_typo = _redact(text_typo)
    assert "to Chiminh city, Vietnam" not in redacted_typo
    assert "[ADDRESS]" in redacted_typo


def test_multiline_address_continuation():
    text = (
        "Dia chi: Le Duc Tho Street, Ward 15, Go Vap\n"
        "District, Ho Chi Minh City, Vietnam\n"
        "Website: https://github.com/Daole200474"
    )
    redacted = _redact(text)
    assert "Le Duc Tho Street, Ward 15, Go Vap" not in redacted
    assert "District, Ho Chi Minh City, Vietnam" not in redacted
    assert redacted.count("[ADDRESS]") >= 1


def test_dob_year_and_unaccented_label():
    text1 = "gay sinh: 04 July 2004\nSkills: Python"
    assert "[DOB]" in _redact(text1)

    text2 = "Nam sinh: 2004\nSkills: Python"
    assert "[DOB]" in _redact(text2)

    text3 = "Sinh nam: 2004\nSkills: Python"
    assert "[DOB]" in _redact(text3)

    text4 = "YOB: 2004\nSkills: Python"
    assert "[DOB]" in _redact(text4)


def test_social_url_with_ocr_split_trailing_digits():
    text = "Website www.linkedin.com/in/daole4 72004\nSkills: Python"
    redacted = _redact(text)
    assert "daole4" not in redacted
    assert "72004" not in redacted
    assert "[PROFILE_URL]" in redacted










