/* =========================================================================
 * i18n.js — MetaboT-Automation 언어 전환 (KR / EN)
 *
 * 전역 API:
 *   window.MetabotI18n = { lang, t(key), data }
 *     lang : 'kr' | 'en'  (기본 'kr')
 *     t()  : 키 → 현재 언어 문구 (사전에 없으면 키 그대로 반환)
 *     data : 키 → { kr, en } 사전
 *
 * 정적 HTML 크롬:
 *   [data-i18n="key"]            → textContent 교체
 *   [data-i18n-placeholder="key"]→ placeholder 속성 교체
 *   [data-i18n-html="key"]       → innerHTML 교체 (값에 마크업 포함 시)
 *
 * 언어 토글:
 *   #lang-toggle 클릭 → localStorage 'metabot_lang' 반전 → location.reload()
 *   (리로드 방식 — JS 렌더 함수들이 로드 시 언어를 읽는다)
 *
 * KR이 기본이며 KR 값은 기존 한국어 문구 그대로 (data-i18n 추가만으로 동일 표시).
 * 반드시 첫 번째 <script>로 로드해야 한다 (이후 JS들이 MetabotI18n.t 사용).
 * ======================================================================= */
(function (global) {
  'use strict';

  var STORAGE_KEY = 'metabot_lang';

  /* ------------------------------ 사전 ------------------------------ */
  var data = {
    /* 헤더 메뉴 */
    brand_sub:            { kr: '바이오 대사체 분석 자동화 — 의뢰서 → 최종 보고서', en: 'Automated Bio-Metabolomics Analysis — Request → Final Report' },
    usage_menu:           { kr: '📖 사용법', en: '📖 Usage Guide' },
    auth_login_btn:       { kr: '🔐 로그인', en: '🔐 Login' },
    auth_logout_btn:      { kr: '로그아웃', en: 'Logout' },
    auth_admin_btn:       { kr: '👥 사용자 관리', en: '👥 Manage Users' },
    auth_login_head:      { kr: '🔐 로그인 — MetaboT-Automation', en: '🔐 Login — MetaboT-Automation' },
    auth_username:        { kr: '아이디', en: 'Username' },
    auth_password:        { kr: '비밀번호', en: 'Password' },
    auth_login_hint:      { kr: '게스트는 데모 샘플 재생만 가능합니다. 실제 분석은 로그인 후 이용할 수 있습니다.', en: 'Guests can replay demo samples only. Log in to run real analyses.' },
    auth_login_failed:    { kr: '아이디 또는 비밀번호가 올바르지 않습니다.', en: 'Incorrect username or password.' },
    auth_network_error:   { kr: '서버에 연결할 수 없습니다.', en: 'Could not reach the server.' },
    auth_users_head:      { kr: '👥 사용자 관리 — 허가 사용자 화이트리스트', en: '👥 Manage Users — Allowed User Whitelist' },
    auth_user_add:        { kr: '➕ 사용자 추가', en: '➕ Add User' },
    auth_users_loading:   { kr: '사용자 목록을 불러오는 중…', en: 'Loading user list…' },
    auth_users_empty:     { kr: '등록된 허가 사용자가 없습니다.', en: 'No allowed users registered.' },
    auth_user_delete:     { kr: '삭제', en: 'Delete' },
    auth_user_deleted:    { kr: '사용자가 삭제되었습니다.', en: 'User deleted.' },
    auth_user_added:      { kr: '사용자가 추가되었습니다.', en: 'User added.' },
    auth_badge_admin:     { kr: '관리자', en: 'Admin' },
    auth_badge_user:      { kr: '사용자', en: 'User' },
    samples_menu:         { kr: '🧪 샘플 다운로드', en: '🧪 Sample Download' },
    sample_dl_request:    { kr: '📄 의뢰서 예시', en: '📄 Sample Request' },
    sample_dl_lcms:       { kr: '📊 LC-MS 데이터 예시', en: '📊 Sample LC-MS Data' },
    sample_dl_volcano:    { kr: '📈 Volcano용 통계 데이터', en: '📈 Stats Data for Volcano' },
    intro_menu:           { kr: '📌 시스템 소개', en: '📌 About System' },
    intro_poster:         { kr: '🖼️ 소개 포스터', en: '🖼️ Intro Poster' },
    intro_briefing:       { kr: '📘 브리핑 보고서', en: '📘 Briefing Report' },
    intro_about:          { kr: '🏢 About AIONLabs', en: '🏢 About AIONLabs' },

    /* 입력바 */
    prompt_placeholder:   { kr: '분석 의뢰서와 LC-MS 데이터를 업로드하고 분석 목적을 입력하세요', en: 'Upload the analysis request and LC-MS data, then describe your analysis goal' },
    chip_metabolomics:    { kr: '🧬 대사체 분석', en: '🧬 Metabolomics Analysis' },
    run_btn:              { kr: '▶️ 분석 시작', en: '▶️ Start Analysis' },
    run_btn_short:        { kr: '분석 시작', en: 'Start Analysis' },

    /* 사이드바 */
    side_run:             { kr: '🧪 분석 실행', en: '🧪 Run Analysis' },
    side_result:          { kr: '📊 분석 결과', en: '📊 Results' },
    side_admin:           { kr: '⚙️ 관리자', en: '⚙️ Admin' },

    /* 업로드 패널 */
    upload_title:         { kr: '🧬 MetaboT-Automation — 대사체 분석 자동화', en: '🧬 MetaboT-Automation — Automated Metabolomics Analysis' },
    samples_head:         { kr: '🧪 데모 샘플 선택', en: '🧪 Demo Sample Selection' },
    samples_head_hint:    { kr: '샘플을 클릭하면 상세 내용과 결과 미리보기가 채워집니다', en: 'Click a sample to load its details and result previews' },
    upload_request_label: { kr: '의뢰서', en: 'Request' },
    upload_csv_label:     { kr: '질량분석/통계 CSV', en: 'MS/Stats CSV' },
    upload_instruction_label: { kr: '추가 지시사항', en: 'Additional Instructions' },
    optional:             { kr: '선택', en: 'optional' },
    file_none:            { kr: '선택된 파일 없음', en: 'No file selected' },
    instruction_placeholder: { kr: '분석 목적, 비교군, 관심 대사경로 등을 입력하세요 (선택)', en: 'Enter the analysis goal, comparison groups, pathways of interest, etc. (optional)' },

    /* 파이프라인 */
    pipeline_head:        { kr: '파이프라인 노드', en: 'Pipeline' },
    summary_progress:     { kr: '진행', en: 'Progress' },
    summary_duration:     { kr: '소요', en: 'Elapsed' },
    node_role_0:          { kr: '의뢰서·데이터 파싱 → 정형 JSON', en: 'Parse request & data → structured JSON' },
    node_role_1:          { kr: '질문 분류 · 유효성 검증', en: 'Question classification · validation' },
    node_role_2:          { kr: '한국어 엔티티 매핑 · 엔티티 해석', en: 'Entity mapping · interpretation' },
    node_role_3:          { kr: '지식그래프(ENPKG) 질의 · 자가수정', en: 'Knowledge-graph (ENPKG) query · self-correction' },
    node_role_4:          { kr: 'RAG 논문 검증 · 최종 보고서', en: 'RAG paper verification · final report' },

    /* 실행 로그 */
    log_head:             { kr: '실행 로그', en: 'Agent Logs' },
    log_hint:             { kr: '최신 항목이 하단에 추가됩니다', en: 'Newest entries appear at the bottom' },
    log_empty:            { kr: '의뢰서와 데이터를 업로드하고 <b>분석 시작</b>을 누르면<br />에이전트 로그가 여기에 스트리밍됩니다.', en: 'Upload a request and data, then press <b>Start Analysis</b> — agent logs will stream here.' },

    /* 결과 뷰 */
    result_hint:          { kr: '🧪 샘플을 선택하고 ▶️ 분석 시작을 누르면 결과가 여기에 표시됩니다.', en: '🧪 Select a sample and press ▶️ Start Analysis — results will appear here.' },
    go_run:               { kr: '🧪 분석 실행으로 이동', en: '🧪 Go to Run Analysis' },
    result_head:          { kr: '결과', en: 'Results' },
    score_label:          { kr: '리뷰', en: 'Review' },

    /* 탭 6종 */
    tab_doc:              { kr: '📝 AI 보고서', en: '📝 AI Report' },
    tab_request:          { kr: '📄 의뢰서', en: '📄 Request' },
    tab_data:             { kr: '📊 데이터', en: '📊 Data' },
    tab_code:             { kr: '📋 분석 결과', en: '📋 Analysis Results' },
    tab_viz:              { kr: '📊 통계 시각화', en: '📊 Statistics & Viz' },
    tab_review:           { kr: '📋 파이프라인 요약', en: '📋 Pipeline Summary' },

    /* 결과 탭 빈 상태 */
    ph_doc:               { kr: '분석 보고서(최종 보고서)가 여기에 표시됩니다.', en: 'The analysis report (final report) will appear here.' },
    ph_request:           { kr: '의뢰서(분석 요청 문서)가 여기에 표시됩니다.', en: 'The request document will appear here.' },
    ph_data:              { kr: '원본 데이터 테이블(LC-MS 피처)이 여기에 표시됩니다.', en: 'The raw data table (LC-MS features) will appear here.' },
    ph_code:              { kr: 'SPARQL 조회 결과(동정 테이블)가 여기에 표시됩니다.', en: 'SPARQL query results (identification table) will appear here.' },
    ph_review:            { kr: 'RAG 논문 검증 결과 · 파이프라인 요약이 여기에 표시됩니다.', en: 'RAG paper verification results · pipeline summary will appear here.' },
    ph_viz:               { kr: 'Volcano Plot이 여기에 표시됩니다. (질량분석/통계 CSV 필요)', en: 'The Volcano Plot will appear here. (MS/stats CSV required)' },

    /* 관리자 */
    admin_title:          { kr: '관리자 페이지 (준비 중)', en: 'Admin Page (Coming Soon)' },
    admin_desc:           { kr: '라운드 3에서 구현 예정 — 데모 샘플 관리 · 실행 이력 · 파이프라인 설정 기능이 제공됩니다.', en: 'Planned for Round 3 — demo sample management, run history, and pipeline configuration.' },

    /* 사용법 모달 */
    usage_head:           { kr: '📖 사용법 — MetaboT-Automation 데모', en: '📖 Usage Guide — MetaboT-Automation Demo' },
    usage_s1_title:       { kr: '① 파일/샘플 선택', en: '① Select File / Sample' },
    usage_s1_desc:        { kr: '의뢰서(PDF/TXT/MD)와 질량분석/통계 CSV를 업로드하거나, 업로드 패널의 🧪 데모 샘플 5종 중 하나를 클릭합니다. 샘플을 선택하면 프롬프트와 결과 미리보기(📝 보고서 · 📄 의뢰서 · 📊 데이터 · 📊 Volcano)가 즉시 채워집니다.', en: 'Upload a request (PDF/TXT/MD) and an MS/stats CSV, or click one of the 🧪 5 demo samples in the upload panel. Selecting a sample instantly fills the prompt and result previews (📝 Report · 📄 Request · 📊 Data · 📊 Volcano).' },
    usage_s2_title:       { kr: '② ▶️ 분석 시작', en: '② ▶️ Start Analysis' },
    usage_s2_desc:        { kr: '▶️ 분석 시작을 누르면 AI 에이전트 파이프라인(의뢰서 파싱 → 한국어 엔티티 매핑 → 지식그래프 조회 → RAG 보고서)이 5단계로 자동 실행됩니다. 왼쪽 파이프라인 노드와 실행 로그 타임라인에서 진행 상황을 실시간으로 확인할 수 있습니다.', en: 'Press ▶️ Start Analysis to run the 5-stage AI agent pipeline (request parsing → entity mapping → knowledge-graph query → RAG report). Watch live progress in the pipeline nodes and the agent log timeline.' },
    usage_s3_title:       { kr: '③ 결과 확인', en: '③ Review Results' },
    usage_s3_desc:        { kr: '완료 후 결과 패널의 6개 탭에서 최종 결과를 확인합니다. 📝 AI 보고서(다운로드 가능) · 📄 의뢰서 · 📊 데이터 · 📋 분석 결과 · 📊 통계 시각화(Volcano/PCA/Heatmap/Box Plot 선택) · 📋 파이프라인 요약.', en: 'After completion, check the final results across the 6 tabs: 📝 AI Report (downloadable) · 📄 Request · 📊 Data · 📋 Analysis Results · 📊 Statistics & Viz (Volcano/PCA/Heatmap/Box Plot) · 📋 Pipeline Summary.' },

    /* 모달 공통 */
    download_original:    { kr: '⬇ 원본 다운로드', en: '⬇ Download Original' },

    /* About 모달 (AIONLabs) */
    about_head:           { kr: '🏢 About AIONLabs', en: '🏢 About AIONLabs' },
    about_tagline:        { kr: '16년 경험의 개발 파트너', en: '16 Years of Engineering Excellence' },
    about_desc:           { kr: 'AI/IoT 백엔드 인프라부터 웹/앱 풀스택 개발까지. 프리랜서 개발자 · 프로젝트 단위 협업 · 기술 컨설팅', en: 'From AI/IoT Backend Infrastructure to Full-Stack Web/App Development. Freelance Developer · Project-Based Collaboration · Tech Consulting' },
    about_email_label:    { kr: '이메일', en: 'Email' },
    about_phone_label:    { kr: '연락처', en: 'Contact' },

    /* 푸터 (AIONLabs 소개 — 전화번호 제외) */
    footer_sub:           { kr: '바이오 대사체 분석 자동화 — 의뢰서 → 최종 보고서', en: 'Automated Metabolomics Analysis — Request to Final Report' },
    footer_about_label:   { kr: 'AIONLabs 소개', en: 'About AIONLabs' },

    /* 샘플 목록/상세 */
    sample_row_state:     { kr: '클릭하여 선택', en: 'Click to select' },
    loading:              { kr: '로드 중…', en: 'Loading…' },
    selected:             { kr: '✓ 선택됨', en: '✓ Selected' },
    load_failed:          { kr: '로드 실패', en: 'Load failed' },
    detail_features:      { kr: '분석 피처', en: 'Features' },
    detail_sig_meta:      { kr: '유의 대사체', en: 'Significant metabolites' },
    detail_preview:       { kr: '의뢰서·데이터 미리보기 제공', en: 'Request & data preview included' },
    count_unit:           { kr: '건', en: '' },
    cnt_item:             { kr: '개', en: '' },
    samples_loading:      { kr: '샘플 목록을 불러오는 중…', en: 'Loading sample list…' },
    samples_load_failed:  { kr: '샘플 목록을 불러오지 못했습니다. (demo_data/index.json 확인 — ', en: 'Failed to load the sample list. (check demo_data/index.json — ' },
    review_empty_run:     { kr: '▶️ 분석 시작을 누르면 파이프라인 요약이 여기에 표시됩니다.', en: 'Press ▶️ Start Analysis — the pipeline summary will appear here.' },

    /* 통계/EDA */
    eda_head:             { kr: '🔍 EDA 탐색적 분석', en: '🔍 EDA Exploratory Analysis' },
    stats_head:           { kr: '📋 통계 수치 요약', en: '📋 Statistical Summary' },
    stats_total:          { kr: '총', en: 'Total' },
    stats_sig:            { kr: '유의', en: 'significant' },
    stats_ns:             { kr: '비유의', en: 'non-significant' },
    stat_mean:            { kr: '평균', en: 'mean' },
    stat_median:          { kr: '중앙값', en: 'median' },
    stat_outliers:        { kr: '이상치', en: 'outliers' },
    th_metabolite:        { kr: '대사체', en: 'Metabolite' },
    th_log2fc:            { kr: 'log₂ Fold Change', en: 'log₂ Fold Change' },
    th_pvalue:            { kr: 'p-value', en: 'p-value' },
    th_sig:               { kr: '유의성', en: 'Significance' },
    stat_up:              { kr: '↑ 상승', en: '↑ Up' },
    stat_down:            { kr: '↓ 하강', en: '↓ Down' },

    /* 차트 카드 제목 8종 */
    chart_volcano:        { kr: 'Volcano Plot', en: 'Volcano Plot' },
    chart_pca:            { kr: 'PCA Score Plot', en: 'PCA Score Plot' },
    chart_heatmap:        { kr: 'Heatmap (z-score)', en: 'Heatmap (z-score)' },
    chart_box:            { kr: 'Box Plot', en: 'Box Plot' },
    chart_corr:           { kr: '상관관계 히트맵 (Pearson)', en: 'Correlation Heatmap (Pearson)' },
    chart_histfc:         { kr: 'log₂FC 분포', en: 'log₂FC Distribution' },
    chart_histp:          { kr: '-log₁₀(p) 분포', en: '-log₁₀(p) Distribution' },
    chart_intensity:      { kr: 'Intensity 분포', en: 'Intensity Distribution' },
    volcano_title:        { kr: 'Volcano Plot — 대사체 차등 발현', en: 'Volcano Plot — Differential Metabolite Expression' },
    pca_title:            { kr: 'PCA Score Plot — 그룹 간 대사체 분포', en: 'PCA Score Plot — Metabolite Distribution Across Groups' },
    heatmap_title:        { kr: 'Heatmap — 대사체 발현 패턴 (z-score)', en: 'Heatmap — Metabolite Expression Patterns (z-score)' },
    box_title:            { kr: 'Box Plot — 그룹별 대사체 상대 농도', en: 'Box Plot — Relative Metabolite Concentrations by Group' },
    box_yaxis:            { kr: '상대 정량 (임의 단위)', en: 'Relative abundance (a.u.)' },
    grp_control:          { kr: '대조군', en: 'Control' },
    grp_treated:          { kr: '처리군', en: 'Treated' },
    hist_title_fc:        { kr: 'log₂FC 분포 히스토그램', en: 'log₂FC Distribution Histogram' },
    hist_title_p:         { kr: '-log₁₀(p) 분포 히스토그램', en: '-log₁₀(p) Distribution Histogram' },
    hist_title_int_log:   { kr: 'Intensity 분포 (log₁₀)', en: 'Intensity Distribution (log₁₀)' },
    hist_title_int:       { kr: 'Intensity 분포', en: 'Intensity Distribution' },
    hist_freq:            { kr: '빈도', en: 'Frequency' },
    hist_hover:           { kr: '구간 %{x}<br>빈도 %{y}', en: 'bin %{x}<br>count %{y}' },
    no_data:              { kr: '데이터 없음', en: 'No data' },

    /* 데이터/문서 탭 */
    data_tab_empty:       { kr: '원본 데이터 테이블이 없습니다. (샘플 data 확인)', en: 'No raw data table. (check sample data)' },
    data_tab_head:        { kr: '원본 데이터 — LC-MS 피처 테이블', en: 'Raw Data — LC-MS Feature Table' },
    doc_download:         { kr: '⬇ 보고서 다운로드 (.md)', en: '⬇ Download Report (.md)' },
    request_download:     { kr: '⬇ 의뢰서 다운로드 (.md)', en: '⬇ Download Request (.md)' },
    doc_empty:            { kr: '*(보고서가 비어 있습니다.)*', en: '*(The report is empty.)*' },
    request_empty:        { kr: '*(의뢰서가 없습니다.)*', en: '*(No request document.)*' },
    doc_meta_suffix:      { kr: '자 · MetaboT-Automation 리포트', en: ' chars · MetaboT-Automation Report' },
    req_meta_suffix:      { kr: '자 · 분석 의뢰서', en: ' chars · Analysis Request' },
    viz_no_data:          { kr: 'Volcano Plot 데이터(질량분석/통계 CSV)가 없습니다.<br>CSV를 업로드하고 다시 실행해 주세요. (컬럼: Metabolite_Name · log2_Fold_Change · p_value)', en: 'No Volcano Plot data (MS/stats CSV).<br>Upload a CSV and re-run. (columns: Metabolite_Name · log2_Fold_Change · p_value)' },
    viz_parse_fail:       { kr: 'CSV 파싱 실패: ', en: 'CSV parse failed: ' },
    viz_no_cols:          { kr: '필요한 컬럼(Metabolite_Name, log2_Fold_Change, p_value)을 CSV에서 찾을 수 없습니다.', en: 'Required columns (Metabolite_Name, log2_Fold_Change, p_value) not found in the CSV.' },
    viz_no_plotly:        { kr: 'Plotly.js를 로드하지 못했습니다. (src/vendor/plotly.min.js 확인)', en: 'Failed to load Plotly.js. (check src/vendor/plotly.min.js)' },
    viz_pending:          { kr: '분석이 완료되면 Volcano Plot이 여기에 표시됩니다.', en: 'The Volcano Plot will appear here once the analysis completes.' },
    viz_points_empty:     { kr: 'Volcano Plot 데이터가 없습니다. (샘플 volcano.points 확인)', en: 'No Volcano Plot data. (check sample volcano.points)' },
    viz_read_fail:        { kr: 'CSV를 읽지 못했습니다.', en: 'Failed to read the CSV.' },
    code_empty:           { kr: '동정 결과 테이블이 없습니다. (샘플 table 확인)', en: 'No identification result table. (check sample table)' },
    code_empty_backend:   { kr: '동정 결과 테이블이 없습니다. (backend csvs가 비어 있음)', en: 'No identification result table. (backend csvs is empty)' },
    code_head:            { kr: '동정 결과', en: 'Identification Results' },
    rows_omitted:         { kr: '… 외 ', en: '… ' },
    rows_unit:            { kr: '행 생략', en: ' rows omitted' },

    /* 파이프라인 요약 */
    summary_head:         { kr: '실행 요약', en: 'Run Summary' },
    summary_steps_head:   { kr: '파이프라인 단계', en: 'Pipeline Steps' },
    summary_result_head:  { kr: '결과 요약', en: 'Result Summary' },
    sum_sample:           { kr: '샘플', en: 'Sample' },
    sum_status:           { kr: '상태', en: 'Status' },
    sum_status_done:      { kr: '완료 (데모 시뮬레이션)', en: 'Done (demo simulation)' },
    sum_status_done_real: { kr: '완료 (done)', en: 'Done (done)' },
    sum_done_steps:       { kr: '완료 단계', en: 'Completed Steps' },
    sum_duration:         { kr: '소요 시간', en: 'Elapsed Time' },
    sum_request_file:     { kr: '의뢰서 파일', en: 'Request File' },
    sum_data_csv:         { kr: '분석 CSV', en: 'Analysis CSV' },
    sum_demo_sample:      { kr: '(데모 샘플)', en: '(demo sample)' },
    sum_no_summary:       { kr: '(요약 없음)', en: '(no summary)' },
    sum_none:             { kr: '(없음)', en: '(none)' }
  };

  /* ---------------------------- 언어 결정 ---------------------------- */
  var lang = 'kr';
  try {
    if (global.localStorage.getItem(STORAGE_KEY) === 'en') lang = 'en';
  } catch (e) { /* localStorage 불가 환경 — 기본 kr 유지 */ }

  /* ------------------------------ t() ------------------------------ */
  function t(key) {
    var entry = data[key];
    if (!entry) return key;
    return (entry[lang] !== undefined && entry[lang] !== null) ? entry[lang] : entry.kr;
  }

  /* -------------------- 정적 HTML [data-i18n] 적용 -------------------- */
  function apply() {
    var els = document.querySelectorAll('[data-i18n]');
    for (var i = 0; i < els.length; i++) {
      els[i].textContent = t(els[i].getAttribute('data-i18n'));
    }
    var htmls = document.querySelectorAll('[data-i18n-html]');
    for (var j = 0; j < htmls.length; j++) {
      htmls[j].innerHTML = t(htmls[j].getAttribute('data-i18n-html'));
    }
    var phs = document.querySelectorAll('[data-i18n-placeholder]');
    for (var k = 0; k < phs.length; k++) {
      phs[k].setAttribute('placeholder', t(phs[k].getAttribute('data-i18n-placeholder')));
    }
    var toggle = document.getElementById('lang-toggle');
    if (toggle) toggle.textContent = lang === 'en' ? '🌐 KR' : '🌐 EN';
    try { document.documentElement.setAttribute('lang', lang === 'en' ? 'en' : 'ko'); } catch (e) { /* noop */ }
  }

  /* -------------------- 언어 토글 (리로드 방식) -------------------- */
  function bindToggle() {
    var toggle = document.getElementById('lang-toggle');
    if (!toggle) return;
    toggle.addEventListener('click', function () {
      var next = lang === 'en' ? 'kr' : 'en';
      try { global.localStorage.setItem(STORAGE_KEY, next); } catch (e) { /* noop */ }
      global.location.reload();
    });
  }

  global.MetabotI18n = { lang: lang, t: t, data: data };

  /* script가 body 끝에 위치하므로 대부분의 DOM은 이미 파싱됨 —
   * 즉시 적용 + (모달 등 script 아래 요소 대비) DOMContentLoaded에도 적용 */
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { apply(); bindToggle(); });
  } else {
    apply();
    bindToggle();
  }
})(window);
