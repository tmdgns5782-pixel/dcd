// ===== 쿼리: 원본 =====
// HDS 안전장부 본사 취합 - 쿼리 이름: 원본
// '설정' 시트의 취합폴더 칸에 적은 폴더(하위 폴더 포함)의 사업장 파일에서
// 이름이 '취합'으로 시작하는 표를 모두 꺼내 한 표로 합칩니다.
// 열 수 없는 파일은 멈추지 않고 '구분 = 오류' 줄 하나로 남깁니다.
// 빈 줄(값·판정 모두 빈칸)과 F07 날짜별 줄(구분 = 일별)은 싣지 않습니다 — F07 은 요약 줄로 셉니다.
let
    Cols = {"양식", "양식명", "사업장코드", "사업장명", "기간", "기준일", "작성자", "상태", "구분", "순번", "항목코드", "항목명", "값", "판정", "비고", "조치내용", "조치완료일", "문서키"},
    RawPath = Excel.CurrentWorkbook(){[Name = "취합폴더"]}[Content]{0}[Column1],
    FolderPath = Text.Trim(Text.From(RawPath), {" ", Character.FromNumber(34)}),
    Source = Folder.Files(FolderPath),
    Files = Table.SelectRows(Source, each List.Contains({".xlsx", ".xlsm"}, Text.Lower([Extension]))
        and not Text.StartsWith([Name], "~$")
        and not Text.Contains([Name], "본사_취합관리")),
    ErrorRow = (reason as text) as table =>
        #table(Cols, {List.Transform(Cols, each if _ = "구분" then "오류" else if _ = "항목명" then reason else null)}),
    ReadOne = (content as binary) as table =>
        let
            Book = Excel.Workbook(content, null, true),
            Found = Table.SelectRows(Book, each [Kind] = "Table" and Text.StartsWith([Name], "취합")),
            Parts = List.Transform(Found[Data], each Table.SelectColumns(_, Cols, MissingField.UseNull)),
            Result = if List.IsEmpty(Parts) then ErrorRow("취합 표가 없는 파일") else Table.Combine(Parts)
        in
            Result,
    Read = Table.AddColumn(Files, "Rows", each try Table.Buffer(ReadOne([Content])) otherwise ErrorRow("열 수 없는 파일(암호·손상·열려 있음)")),
    Slim = Table.SelectColumns(Read, {"Name", "Date modified", "Rows"}),
    Expanded = Table.ExpandTableColumn(Slim, "Rows", Cols, Cols),
    Renamed = Table.RenameColumns(Expanded, {{"Name", "파일명"}, {"Date modified", "수정일시"}}),
    NoErrors = Table.ReplaceErrorValues(Renamed, List.Transform(Cols, each {_, null})),
    IsBlank = (v as any) as logical => v = null or (v is text and Text.Trim(v) = ""),
    Kept = Table.SelectRows(NoErrors, each not IsBlank([#"구분"]) and [#"구분"] <> "일별"
        and ([#"구분"] = "META" or [#"구분"] = "오류" or not (IsBlank([#"값"]) and IsBlank([#"판정"])))),
    Ordered = Table.SelectColumns(Kept, Cols & {"파일명", "수정일시"}),
    Typed = Table.TransformColumnTypes(Ordered, {{"수정일시", type datetime}})
in
    Typed

// ===== 쿼리: 조치 =====
// HDS 안전장부 본사 취합 - 쿼리 이름: 조치
// 원본 쿼리에서 조치 대상(구분 점검·조치, 판정 주의·불량)만 골라
// 위험도·기한·상태·경과일을 붙입니다. 불량 = 높음(기한 1일), 주의 = 보통(7일).
// 발생일: 조치 줄은 값(점검일·발생일), 점검 줄은 문서의 기준일.
let
    Source = #"원본",
    Today = Date.From(DateTime.LocalNow()),
    IsBlank = (v as any) as logical => v = null or (v is text and Text.Trim(v) = ""),
    ToDate = (v as any) as nullable date =>
        if v = null then null
        else if v is date then v
        else if v is datetime then Date.From(v)
        else if v is number then (try Date.From(v) otherwise null)
        else
            let
                t = Text.Trim(Text.From(v)),
                d = try #date(Number.From(Text.Start(t, 4)), Number.From(Text.Middle(t, 5, 2)), Number.From(Text.Middle(t, 8, 2))) otherwise null
            in
                if Text.Length(t) >= 10 then d else null,
    Targets = Table.SelectRows(Source, each ([#"구분"] = "점검" or [#"구분"] = "조치") and ([#"판정"] = "주의" or [#"판정"] = "불량")),
    AddDate = Table.AddColumn(Targets, "발생일", each if [#"구분"] = "조치" and ToDate([#"값"]) <> null then ToDate([#"값"]) else ToDate([#"기준일"]), type nullable date),
    AddRisk = Table.AddColumn(AddDate, "위험도", each if [#"판정"] = "불량" then "높음" else "보통", type text),
    AddDue = Table.AddColumn(AddRisk, "기한", each if [#"발생일"] = null then null else Date.AddDays([#"발생일"], if [#"판정"] = "불량" then 1 else 7), type nullable date),
    AddDone = Table.AddColumn(AddDue, "완료일", each ToDate([#"조치완료일"]), type nullable date),
    AddState = Table.AddColumn(AddDone, "상태", each if not IsBlank([#"조치완료일"]) then "완료" else if [#"기한"] <> null and Today > [#"기한"] then "기한경과" else "진행중", type text),
    AddDays = Table.AddColumn(AddState, "경과일", each if [#"발생일"] = null then null else Duration.Days((if [#"완료일"] <> null then [#"완료일"] else Today) - [#"발생일"]), Int64.Type),
    AddOrder = Table.AddColumn(AddDays, "정렬", each if [#"상태"] = "기한경과" then 1 else if [#"상태"] = "진행중" then 2 else 3, Int64.Type),
    Sorted = Table.Sort(AddOrder, {{"정렬", Order.Ascending}, {"기한", Order.Ascending}, {"사업장코드", Order.Ascending}}),
    Result = Table.SelectColumns(Sorted, {"사업장코드", "사업장명", "양식", "발생일", "항목코드", "항목명", "판정", "위험도", "기한", "비고", "조치내용", "조치완료일", "상태", "경과일", "파일명"})
in
    Result

// ===== 쿼리: 일일점검_일별 =====
// (선택) HDS 안전장부 본사 취합 - 쿼리 이름: 일일점검_일별
// F07 일일점검의 날짜별 줄(구분 = 일별)만 따로 봅니다. 줄이 아주 많으니 시트에 싣지 말고
// '연결만 만들기'로 두었다가 필요할 때 피벗 테이블로 봅니다. 설정의 기준 연월 파일만 읽습니다.
let
    Cols = {"양식", "양식명", "사업장코드", "사업장명", "기간", "기준일", "작성자", "상태", "구분", "순번", "항목코드", "항목명", "값", "판정", "비고", "조치내용", "조치완료일", "문서키"},
    RawPath = Excel.CurrentWorkbook(){[Name = "취합폴더"]}[Content]{0}[Column1],
    FolderPath = Text.Trim(Text.From(RawPath), {" ", Character.FromNumber(34)}),
    MonthKey = Text.From(Excel.CurrentWorkbook(){[Name = "기준월키"]}[Content]{0}[Column1]),
    Source = Folder.Files(FolderPath),
    Files = Table.SelectRows(Source, each Text.Lower([Extension]) = ".xlsx"
        and not Text.StartsWith([Name], "~$")
        and Text.Contains([Name], "_F07_" & MonthKey)),
    Read = Table.AddColumn(Files, "Rows", each try Table.Buffer(Table.SelectColumns(Excel.Workbook([Content], null, true){[Name = "취합_F07", Kind = "Table"]}[Data], Cols, MissingField.UseNull)) otherwise #table(Cols, {})),
    Slim = Table.SelectColumns(Read, {"Name", "Rows"}),
    Expanded = Table.ExpandTableColumn(Slim, "Rows", Cols, Cols),
    Renamed = Table.RenameColumns(Expanded, {{"Name", "파일명"}}),
    IsBlank = (v as any) as logical => v = null or (v is text and Text.Trim(v) = ""),
    Daily = Table.SelectRows(Renamed, each [#"구분"] = "일별" and not (IsBlank([#"값"]) and IsBlank([#"판정"])))
in
    Daily
