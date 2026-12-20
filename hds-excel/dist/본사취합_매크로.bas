Attribute VB_Name = "HDSCollect"
' HDS safety ledger - collect site workbooks into this HQ workbook.
' Run: Alt+F8 -> CollectSiteFiles.
' Korean text is stored as \uXXXX and decoded by U(), so the module imports cleanly on any Windows code page.
' Cells are found by defined names: HQ_FOLDER, HQ_LAST, HQ_COUNT, HQ_LOG, HQ_SITES (HQ book) and SITE_CODE, SITE_NAME (site book).
Option Explicit

Private Const DATA_ROW As Long = 7
Private Const KEY_ROW As Long = 6
Private Const COL_KEY_ROW0 As Long = 5
Private Const COL_FIRST As Long = 4

Public Sub CollectSiteFiles()
    Dim hq As Workbook, folder As String, sep As String
    Dim cFolder As Range, cLast As Range, cCount As Range, logTop As Range, logWs As Worksheet
    Dim oldCalc As Long, changed As Boolean
    Set hq = ThisWorkbook
    Set cFolder = NamedCell(hq, "HQ_FOLDER")
    Set cLast = NamedCell(hq, "HQ_LAST")
    Set cCount = NamedCell(hq, "HQ_COUNT")
    Set logTop = NamedCell(hq, "HQ_LOG")
    If cFolder Is Nothing Or logTop Is Nothing Then
        Notify U("\uBCF8\uC0AC \uCDE8\uD569 \uD30C\uC77C\uC774 \uC544\uB2D9\uB2C8\uB2E4(\uC774\uB984 \uC815\uC758 HQ_FOLDER\u00B7HQ_LOG\uB97C \uCC3E\uC9C0 \uBABB\uD568)."), vbExclamation
        Exit Sub
    End If
    Set logWs = logTop.Worksheet
    sep = "\"
    If InStr(hq.Path, "/") > 0 Then sep = "/"
    folder = Trim(S2(cFolder.Cells(1, 1).Value))
    If folder = "" Then folder = hq.Path & sep & U("\uC0AC\uC5C5\uC7A5 \uD30C\uC77C")
    If Right(folder, 1) <> sep Then folder = folder & sep
    If Not FolderExists(folder) Then
        Notify U("\uD3F4\uB354\uAC00 \uC5C6\uC2B5\uB2C8\uB2E4: ") & folder, vbExclamation
        Exit Sub
    End If

    ' 1) list the workbooks in the folder
    Dim files() As String, n As Long, f As String
    ReDim files(0)
    f = Dir(folder & "*.xls*")
    Do While f <> ""
        If Left(f, 2) <> "~$" And LCase(f) <> LCase(hq.Name) Then
            n = n + 1
            ReDim Preserve files(n)
            files(n) = f
        End If
        f = Dir()
    Loop
    If n = 0 Then
        Notify U("\uD3F4\uB354\uC5D0 \uC5D1\uC140 \uD30C\uC77C\uC774 \uC5C6\uC2B5\uB2C8\uB2E4: ") & folder, vbExclamation
        Exit Sub
    End If

    On Error GoTo Fail
    oldCalc = Application.Calculation
    changed = True
    Application.ScreenUpdating = False
    Application.DisplayAlerts = False
    Application.EnableEvents = False
    Application.Calculation = xlCalculationManual

    ' 2) clear the collected sheets and the log
    Dim ws As Worksheet, k As Long, nextRows() As Long
    ReDim nextRows(1 To hq.Worksheets.Count)
    For k = 1 To hq.Worksheets.Count
        Set ws = hq.Worksheets(k)
        nextRows(k) = DATA_ROW
        If S2(ws.Cells(KEY_ROW, 1).Value) = "_site" Then ClearData ws
    Next k
    Dim lastLog As Long, logRow As Long
    logRow = logTop.Row + 1
    lastLog = LastUsedRow(logWs)
    If lastLog >= logRow Then logWs.Range(logWs.Cells(logRow, logTop.Column), logWs.Cells(lastLog, logTop.Column + 6)).ClearContents

    ' 3) read the site code and saved time of every file; keep the newest file per site
    Dim codes() As String, stamps() As Date, ok() As Boolean, i As Long, j As Long
    Dim wb As Workbook, wasOpen As Boolean, cSite As Range, nowStamp As Date
    ReDim codes(n): ReDim stamps(n): ReDim ok(n)
    nowStamp = Now
    For i = 1 To n
        stamps(i) = FileStamp(folder & files(i))
        Set wb = OpenBook(folder, files(i), wasOpen)
        If wb Is Nothing Then
            WriteLog logWs, logTop.Column, logRow, nowStamp, files(i), "", "", 0, stamps(i), U("\uC5F4\uC9C0 \uBABB\uD588\uC2B5\uB2C8\uB2E4.")
        Else
            Set cSite = NamedCell(wb, "SITE_CODE")
            If cSite Is Nothing Then
                WriteLog logWs, logTop.Column, logRow, nowStamp, files(i), "", "", 0, stamps(i), U("\uC0AC\uC5C5\uC7A5 \uC7A5\uBD80\uAC00 \uC544\uB2D9\uB2C8\uB2E4(\uAC74\uB108\uB700).")
            Else
                codes(i) = Trim(S2(cSite.Cells(1, 1).Value))
                If codes(i) = "" Then
                    WriteLog logWs, logTop.Column, logRow, nowStamp, files(i), "", "", 0, stamps(i), U("\uC2DC\uC791 \uC2DC\uD2B8\uC5D0 \uC0AC\uC5C5\uC7A5 \uCF54\uB4DC\uAC00 \uBE44\uC5B4 \uC788\uC2B5\uB2C8\uB2E4(\uAC74\uB108\uB700).")
                Else
                    ok(i) = True
                End If
            End If
            If Not wasOpen Then wb.Close SaveChanges:=False
        End If
    Next i
    For i = 1 To n
        If ok(i) Then
            For j = 1 To n
                If j <> i And ok(j) And codes(j) = codes(i) Then
                    If stamps(j) > stamps(i) Or (stamps(j) = stamps(i) And j > i) Then
                        ok(i) = False
                        WriteLog logWs, logTop.Column, logRow, nowStamp, files(i), codes(i), "", 0, stamps(i), U("\uAC19\uC740 \uC0AC\uC5C5\uC7A5\uC758 \uB354 \uCD5C\uADFC \uD30C\uC77C\uC774 \uC788\uC5B4 \uAC74\uB108\uB700: ") & files(j)
                        Exit For
                    End If
                End If
            Next j
        End If
    Next i

    ' 4) copy the records
    Dim total As Long, cnt As Long, used As Long, note As String, src As Worksheet
    For i = 1 To n
        If ok(i) Then
            Set wb = OpenBook(folder, files(i), wasOpen)
            If wb Is Nothing Then
                WriteLog logWs, logTop.Column, logRow, nowStamp, files(i), codes(i), "", 0, stamps(i), U("\uC5F4\uC9C0 \uBABB\uD588\uC2B5\uB2C8\uB2E4.")
            Else
                cnt = 0
                note = ""
                For k = 1 To hq.Worksheets.Count
                    Set ws = hq.Worksheets(k)
                    If S2(ws.Cells(KEY_ROW, 1).Value) = "_site" Then
                        Set src = GetSheet(wb, ws.Name)
                        If src Is Nothing Then
                            note = note & U("\uC2DC\uD2B8 \uC5C6\uC74C: ") & ws.Name & "; "
                        Else
                            cnt = cnt + CopySheet(src, ws, nextRows(k))
                        End If
                    End If
                Next k
                If Not SiteKnown(hq, codes(i)) Then note = note & U("\uC0AC\uC5C5\uC7A5 \uC2DC\uD2B8\uC5D0 \uC5C6\uB294 \uCF54\uB4DC\uC785\uB2C8\uB2E4. ")
                WriteLog logWs, logTop.Column, logRow, nowStamp, files(i), codes(i), NamedText(wb, "SITE_NAME"), cnt, stamps(i), note
                total = total + cnt
                used = used + 1
                If Not wasOpen Then wb.Close SaveChanges:=False
            End If
        End If
    Next i

    If Not cLast Is Nothing Then cLast.Cells(1, 1).Value = nowStamp
    If Not cCount Is Nothing Then cCount.Cells(1, 1).Value = used
    RestoreApp oldCalc
    Notify U("\uCDE8\uD569\uC744 \uB9C8\uCCE4\uC2B5\uB2C8\uB2E4.") & vbCrLf & U("\uC77D\uC740 \uC0AC\uC5C5\uC7A5 \uD30C\uC77C: ") & used & vbCrLf & U("\uAC00\uC838\uC628 \uAE30\uB85D\u00B7\uC870\uCE58 \uC904 \uC218: ") & total & vbCrLf & U("\uC790\uC138\uD55C \uB0B4\uC6A9\uC740 \uCDE8\uD569 \uAE30\uB85D \uC2DC\uD2B8\uC5D0 \uC788\uC2B5\uB2C8\uB2E4."), vbInformation
    Exit Sub
Fail:
    Dim msg As String
    msg = Err.Description
    If changed Then RestoreApp oldCalc
    Notify U("\uCDE8\uD569 \uC911 \uC624\uB958\uAC00 \uB0AC\uC2B5\uB2C8\uB2E4: ") & msg, vbCritical
End Sub

Private Sub RestoreApp(oldCalc As Long)
    On Error Resume Next
    Application.Calculation = oldCalc
    Application.Calculate
    Application.EnableEvents = True
    Application.DisplayAlerts = True
    Application.ScreenUpdating = True
End Sub

Private Sub Notify(msg As String, style As Long)
    MsgBox msg, style, "HDS"
End Sub

Private Function NamedCell(wb As Workbook, nm As String) As Range
    On Error Resume Next
    Set NamedCell = wb.Names(nm).RefersToRange
    If Err.Number <> 0 Then Set NamedCell = Nothing
    Err.Clear
End Function

Private Function NamedText(wb As Workbook, nm As String) As String
    Dim c As Range
    Set c = NamedCell(wb, nm)
    If Not c Is Nothing Then NamedText = S2(c.Cells(1, 1).Value)
End Function

Private Function FolderExists(p As String) As Boolean
    On Error Resume Next
    FolderExists = (Len(Dir(p, vbDirectory)) > 0)
    Err.Clear
End Function

Private Function FileStamp(p As String) As Date
    On Error Resume Next
    FileStamp = FileDateTime(p)
    Err.Clear
End Function

Private Function GetSheet(wb As Workbook, nm As String) As Worksheet
    On Error Resume Next
    Set GetSheet = wb.Worksheets(nm)
    If Err.Number <> 0 Then Set GetSheet = Nothing
    Err.Clear
End Function

' Opens a site workbook read-only. A workbook that is already open is used as it is and left open.
Private Function OpenBook(folder As String, fileName As String, wasOpen As Boolean) As Workbook
    Dim w As Workbook, nm As String
    wasOpen = False
    On Error Resume Next
    For Each w In Application.Workbooks
        nm = ""
        nm = w.Name
        If Len(nm) > 0 Then
            If LCase(nm) = LCase(fileName) Then
                Set OpenBook = w
                wasOpen = True
                Exit Function
            End If
        End If
    Next w
    Err.Clear
    Set OpenBook = Workbooks.Open(Filename:=folder & fileName, UpdateLinks:=0, ReadOnly:=True)
    If Err.Number <> 0 Then Set OpenBook = Nothing
    Err.Clear
End Function

Private Sub ClearData(ws As Worksheet)
    Dim lastRow As Long, lastCol As Long
    lastCol = DataColumns(ws)
    lastRow = LastUsedRow(ws)
    If lastRow >= DATA_ROW And lastCol > 0 Then
        ws.Range(ws.Cells(DATA_ROW, 1), ws.Cells(lastRow, lastCol)).ClearContents
    End If
End Sub

Private Function LastUsedRow(ws As Worksheet) As Long
    With ws.UsedRange
        LastUsedRow = .Row + .Rows.Count - 1
    End With
End Function

Private Function LastUsedCol(ws As Worksheet) As Long
    With ws.UsedRange
        LastUsedCol = .Column + .Columns.Count - 1
    End With
End Function

Private Function DataColumns(ws As Worksheet) As Long
    Dim c As Long
    c = 1
    Do While S2(ws.Cells(KEY_ROW, c).Value) <> "" And S2(ws.Cells(KEY_ROW, c).Value) <> "#calc"
        c = c + 1
    Loop
    DataColumns = c - 1
End Function

' Copies the records of one site sheet (row or column layout) to row nextRow of the HQ sheet and moves nextRow
' past them. Returns the record count.
Private Function CopySheet(src As Worksheet, dst As Worksheet, nextRow As Long) As Long
    Dim nDst As Long, keys() As String, c As Long, isCol As Boolean
    nDst = DataColumns(dst)
    If nDst = 0 Then Exit Function
    ReDim keys(1 To nDst)
    For c = 1 To nDst
        keys(c) = S2(dst.Cells(KEY_ROW, c).Value)
    Next c
    If S2(src.Cells(KEY_ROW, 1).Value) = "_site" Then
        isCol = False
    ElseIf S2(src.Cells(COL_KEY_ROW0, 1).Value) = "_site" Then
        isCol = True
    Else
        Exit Function
    End If

    Dim lastR As Long, lastC As Long, data As Variant, srcIdx() As Long, k As Long, r As Long
    ReDim srcIdx(1 To nDst)
    lastR = LastUsedRow(src)
    lastC = LastUsedCol(src)
    If isCol Then
        If lastC < COL_FIRST Then Exit Function
        data = src.Range(src.Cells(1, 1), src.Cells(lastR, lastC)).Value
        For c = 1 To nDst
            srcIdx(c) = 0
            For r = COL_KEY_ROW0 To lastR
                If S2(data(r, 1)) = keys(c) Then
                    srcIdx(c) = r
                    Exit For
                End If
            Next r
        Next c
    Else
        If lastR < DATA_ROW Then Exit Function
        data = src.Range(src.Cells(1, 1), src.Cells(lastR, lastC)).Value
        For c = 1 To nDst
            srcIdx(c) = 0
            For k = 1 To lastC
                If S2(data(KEY_ROW, k)) = keys(c) Then
                    srcIdx(c) = k
                    Exit For
                End If
            Next k
        Next c
    End If
    If srcIdx(1) = 0 Then Exit Function

    ' a record is a column (or row) whose _site cell is not empty
    Dim recs() As Long, nRec As Long, a As Long
    ReDim recs(0)
    If isCol Then
        For a = COL_FIRST To lastC
            If S2(data(srcIdx(1), a)) <> "" Then
                nRec = nRec + 1
                ReDim Preserve recs(nRec)
                recs(nRec) = a
            End If
        Next a
    Else
        For a = DATA_ROW To lastR
            If S2(data(a, srcIdx(1))) <> "" Then
                nRec = nRec + 1
                ReDim Preserve recs(nRec)
                recs(nRec) = a
            End If
        Next a
    End If
    If nRec = 0 Then Exit Function

    Dim outArr() As Variant, v As Variant
    ReDim outArr(1 To nRec, 1 To nDst)
    For a = 1 To nRec
        For c = 1 To nDst
            If srcIdx(c) > 0 Then
                If isCol Then
                    v = data(srcIdx(c), recs(a))
                Else
                    v = data(recs(a), srcIdx(c))
                End If
                outArr(a, c) = CleanValue(v)
            End If
        Next c
    Next a
    dst.Range(dst.Cells(nextRow, 1), dst.Cells(nextRow + nRec - 1, nDst)).Value = outArr
    nextRow = nextRow + nRec
    CopySheet = nRec
End Function

' Errors and empty strings become empty cells. Text that Excel would turn into a number, date or formula
' (for example a Korean year-month label or 3-1) keeps a leading apostrophe so it stays text.
Private Function CleanValue(v As Variant) As Variant
    If IsError(v) Then
        CleanValue = Empty
    ElseIf VarType(v) = vbString Then
        If Len(v) = 0 Then
            CleanValue = Empty
        ElseIf IsNumeric(v) Or IsDate(v) Or InStr(1, "=+-@", Left(v, 1)) > 0 Then
            CleanValue = "'" & v
        Else
            CleanValue = v
        End If
    Else
        CleanValue = v
    End If
End Function

Private Function SiteKnown(hq As Workbook, code As String) As Boolean
    Dim rg As Range, c As Range
    Set rg = NamedCell(hq, "HQ_SITES")
    If rg Is Nothing Then
        SiteKnown = True
        Exit Function
    End If
    For Each c In rg.Cells
        If Trim(S2(c.Value)) = code Then
            SiteKnown = True
            Exit Function
        End If
    Next c
End Function

Private Sub WriteLog(ws As Worksheet, c0 As Long, r As Long, t As Date, fileName As String, code As String, nm As String, cnt As Long, saved As Date, note As String)
    ws.Cells(r, c0).Value = t
    ws.Cells(r, c0).NumberFormat = "yyyy-mm-dd hh:mm"
    ws.Cells(r, c0 + 1).Value = CleanValue(fileName)
    ws.Cells(r, c0 + 2).Value = CleanValue(code)
    ws.Cells(r, c0 + 3).Value = CleanValue(nm)
    ws.Cells(r, c0 + 4).Value = cnt
    If saved > 0 Then
        ws.Cells(r, c0 + 5).Value = saved
        ws.Cells(r, c0 + 5).NumberFormat = "yyyy-mm-dd hh:mm"
    End If
    ws.Cells(r, c0 + 6).Value = CleanValue(note)
    r = r + 1
End Sub

Private Function S2(v As Variant) As String
    If IsError(v) Then
        S2 = ""
    ElseIf IsEmpty(v) Or IsNull(v) Then
        S2 = ""
    Else
        S2 = CStr(v)
    End If
End Function

' Decodes \uXXXX escapes.
Private Function U(s As String) As String
    Dim i As Long, k As Long, cp As Long, outS As String
    i = 1
    Do While i <= Len(s)
        If Mid(s, i, 2) = "\u" And i + 5 <= Len(s) Then
            cp = 0
            For k = 1 To 4
                cp = cp * 16 + InStr(1, "0123456789ABCDEF", UCase(Mid(s, i + 1 + k, 1))) - 1
            Next k
            outS = outS & ChrW(cp)
            i = i + 6
        Else
            outS = outS & Mid(s, i, 1)
            i = i + 1
        End If
    Loop
    U = outS
End Function
