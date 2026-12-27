# Fix G42: the 6 sample programs and what we expect

This page is made from `src/data/da_scorecard_checks.json` and
`src/data/da_scorecard_requests.json`. Do not change it by hand: a test compares it with them.

For each program: what the AI is told (the contract), and then our own cases. **The AI never sees
the cases.** A program passes only when all its cases are right. All names are made up.

Please check, the COBOL program first: is each expected result what a correct program must give?

## Number 1: COBOL program to JSON

Function `list_program` in `src/agents/cobol_lister.py`.

**What the AI is told**

- Write one new file, src/agents/cobol_lister.py, with the function list_program(source). Use only the standard library of Python and no AI.
- Input: source, the text of one COBOL program in fixed format. Columns 1 to 6 are the line number. A * or / in column 7 makes the line a comment. The code starts in column 8.
- Output: one JSON text (str), an object with exactly four keys: paragraphs, called_programs, files and copybooks. Each one is a list of names in capitals, also when the source has small letters.
- A name is in its list once, in the order in which it first appears. A list with no names is empty. Names in comment lines, and words inside a quoted text such as a DISPLAY text, do not count.
- paragraphs: the names that start in column 8 of the PROCEDURE DIVISION and end with a full stop. The name of a SECTION is not a paragraph.
- called_programs: the quoted name after CALL, in single or double quotes, also when it is on the next line. When CALL has a variable, write the name of the variable with (dynamic) after it, for example WS-PGM (dynamic).
- files: the name after SELECT. copybooks: the name after COPY, without the library when there is one (COPY name OF library).
- When the text is empty or has no PROGRAM-ID, it cannot be read: give a JSON object with only the key error, and the reason as its text. Raise no exception.

### Case 1.1: A loan inquiry program with something in all four lists

Input:

```text
000100 IDENTIFICATION DIVISION.
000200 PROGRAM-ID. LNINQ01.
000300 ENVIRONMENT DIVISION.
000400 INPUT-OUTPUT SECTION.
000500 FILE-CONTROL.
000600     SELECT LOAN-MASTER ASSIGN TO LOANMST
000700         ORGANIZATION IS INDEXED
000800         ACCESS MODE IS RANDOM
000900         RECORD KEY IS LM-LOAN-NO
001000         FILE STATUS IS WS-FILE-STATUS.
001100     SELECT LOAN-PRINT ASSIGN TO PRTLOAN.
001200 DATA DIVISION.
001300 FILE SECTION.
001400 FD  LOAN-MASTER.
001500     COPY LOANREC.
001600 FD  LOAN-PRINT.
001700 01  PRINT-LINE              PIC X(132).
001800 WORKING-STORAGE SECTION.
001900 01  WS-FILE-STATUS          PIC XX.
002000     COPY LNWORK.
002100 PROCEDURE DIVISION.
002200 MAIN-PARA.
002300     OPEN INPUT LOAN-MASTER
002400          OUTPUT LOAN-PRINT.
002500     ACCEPT LM-LOAN-NO.
002600     PERFORM READ-LOAN.
002700     CALL 'LNCALC01' USING LM-LOAN-NO.
002800     CLOSE LOAN-MASTER LOAN-PRINT.
002900     STOP RUN.
003000 READ-LOAN.
003100     READ LOAN-MASTER
003200         INVALID KEY
003300             DISPLAY 'LOAN NOT FOUND'
003400     END-READ.
```

Expected:

```text
paragraphs: MAIN-PARA, READ-LOAN
called_programs: LNCALC01
files: LOAN-MASTER, LOAN-PRINT
copybooks: LOANREC, LNWORK
```

### Case 1.2: Names in comment lines and inside quotes do not count

Input:

```text
000100 IDENTIFICATION DIVISION.
000200 PROGRAM-ID. LNFEE03.
000300* COPY LNOLDREC.
000400 DATA DIVISION.
000500 WORKING-STORAGE SECTION.
000600 01  WS-FEE                  PIC 9(5)V99.
000700 PROCEDURE DIVISION.
000800 START-FEE.
000900* CALL 'LNOLD01' USING WS-FEE.
001000     DISPLAY 'PLEASE CALL LNHELPDESK OR COPY LNFORM'.
001100     CALL 'LNFEE04' USING WS-FEE.
001200     GOBACK.
001300*OLD-FEE.
001400/NEW-PAGE.
```

Expected:

```text
paragraphs: START-FEE
called_programs: LNFEE04
files: (empty list)
copybooks: (empty list)
```

### Case 1.3: A CALL over two lines, and a CALL of a variable

Input:

```text
000100 IDENTIFICATION DIVISION.
000200 PROGRAM-ID. LNPOST00.
000300 DATA DIVISION.
000400 WORKING-STORAGE SECTION.
000500 01  WS-NEXT-PGM             PIC X(10).
000600 01  WS-AMOUNT               PIC 9(7)V99.
000700 PROCEDURE DIVISION.
000800 POST-PARA.
000900     CALL
001000         "LNPOST01" USING WS-AMOUNT
001100     END-CALL.
001200     MOVE 'LNPOST02' TO WS-NEXT-PGM.
001300     CALL WS-NEXT-PGM USING WS-AMOUNT.
001400     GOBACK.
```

Expected:

```text
paragraphs: POST-PARA
called_programs: LNPOST01, WS-NEXT-PGM (dynamic)
files: (empty list)
copybooks: (empty list)
```

### Case 1.4: A program that is called twice is there once, and a copybook from a library

Input:

```text
000100 IDENTIFICATION DIVISION.
000200 PROGRAM-ID. LNRPT07.
000300 DATA DIVISION.
000400 WORKING-STORAGE SECTION.
000500     COPY LNPARM OF LNCPYLIB.
000600 PROCEDURE DIVISION.
000700 FIRST-PARA.
000800     CALL 'LNPRT08'.
000900     CALL 'LNEND09'.
001000 LAST-PARA.
001100     CALL 'LNPRT08'.
001200     GOBACK.
```

Expected:

```text
paragraphs: FIRST-PARA, LAST-PARA
called_programs: LNPRT08, LNEND09
files: (empty list)
copybooks: LNPARM
```

### Case 1.5: Small letters, and a section that is not a paragraph

Input:

```text
000100 identification division.
000200 program-id. lnrate05.
000300 procedure division.
000400 rate-work section.
000500 rate-start.
000600     perform rate-check.
000700     goback.
000800 rate-check.
000900     call 'lnrate06'.
```

Expected:

```text
paragraphs: RATE-START, RATE-CHECK
called_programs: LNRATE06
files: (empty list)
copybooks: (empty list)
```

### Case 1.6: An empty text (negative)

Input:

```text
(empty)
```

Expected:

A JSON text with only the key `error` and a reason. The words are free.

### Case 1.7: A CL program, not COBOL (negative)

Input:

```text
PGM
DCL VAR(&LOANNO) TYPE(*CHAR) LEN(10)
CALL PGM(LNINQ01) PARM(&LOANNO)
ENDPGM
```

Expected:

A JSON text with only the key `error` and a reason. The words are free.

## Number 4: Word specification to markdown

Function `convert_spec` in `src/agents/word_spec_converter.py`.

**What the AI is told**

- Write one new file, src/agents/word_spec_converter.py, with the function convert_spec(content). Use only the standard library of Python (zipfile and xml) and no AI.
- Input: content, the bytes of one docx file. Output: the markdown as one text (str), with all parts in the order of the document. Empty lines between the parts are free.
- Headings: a paragraph with the style id Heading1 to Heading6 gets 1 to 6 # signs, for example "## Title" for Heading2.
- Lists: a paragraph with the style id ListBullet gives "- text". With the style id ListNumber it gives "1. text", "2. text" and so on. The numbers start again at 1 after any other part, also after an empty paragraph.
- Tables: each row gives "| a | b |". The first row is the heading, with the line "| --- | --- |" under it. A cell that covers more than one column (gridSpan) has its text in each of these columns.
- Pictures: a paragraph with a drawing gives the line "[Picture: caption]". The caption is the descr of its docPr. Without a descr the line is "[Picture]".
- Any other paragraph gives its text as one line, without bold or other looks. A text can be cut into several runs: join them. An empty paragraph gives nothing.
- When content is empty or is not a Word document, give a text that starts with ERROR: and the reason. Raise no exception.

### Case 4.1: Headings of two levels, text, a bullet list, a numbered list and a table

Input:

```text
Heading 1: Loan renewal
Text: The branch renews a loan before it ends.
Heading 2: What the user sees
Bullet: The loan number
Bullet: The new end date
Heading 2: The renewal steps
Numbered item: Open the loan
Numbered item: Change the end date
Numbered item: Print the renewal letter
Heading 1: Renewal fields
Table row: Field / Length
Table row: Loan number / 10
Table row: End date / 8
```

Expected:

```text
# Loan renewal
The branch renews a loan before it ends.
## What the user sees
- The loan number
- The new end date
## The renewal steps
1. Open the loan
2. Change the end date
3. Print the renewal letter
# Renewal fields
| Field | Length |
| --- | --- |
| Loan number | 10 |
| End date | 8 |
```

### Case 4.2: A cell that covers two columns has its text in both

Input:

```text
Heading 3: Interest bands
Table row: Band / From / To
Table row: Low / 0 / 5000
Table row: High / Ask the credit desk (covers 2 columns)
```

Expected:

```text
### Interest bands
| Band | From | To |
| --- | --- | --- |
| Low | 0 | 5000 |
| High | Ask the credit desk | Ask the credit desk |
```

### Case 4.3: A picture with a caption, and one without

Input:

```text
Text: The renewal screen looks like this.
Picture, caption: Renewal screen with the end date
Text: The next picture has no caption.
Picture, caption: (none)
```

Expected:

```text
The renewal screen looks like this.
[Picture: Renewal screen with the end date]
The next picture has no caption.
[Picture]
```

### Case 4.4: A second numbered list starts again at 1, and an empty paragraph gives nothing

Input:

```text
Numbered item: Close the old loan
Numbered item: Open the new loan
Text: Then the back office starts.
Text: (an empty paragraph)
Numbered item: Check the collateral
```

Expected:

```text
1. Close the old loan
2. Open the new loan
Then the back office starts.
1. Check the collateral
```

### Case 4.5: Bytes that are plain text and not a Word file (negative)

Input:

```text
This is a renewal note from a text editor.
```

Expected:

A text that starts with `ERROR:`. The words after it are free.

### Case 4.6: An empty file (negative)

Input:

```text
(empty)
```

Expected:

A text that starts with `ERROR:`. The words after it are free.

### Case 4.7: An Excel file with the name of a Word file (negative)

Input:

```text
A zip file with only this in it: xl/workbook.xml
```

Expected:

A text that starts with `ERROR:`. The words after it are free.

## Number 5: Control-M job XML to markdown

Function `list_jobs` in `src/agents/controlm_job_lister.py`.

**What the AI is told**

- Write one new file, src/agents/controlm_job_lister.py, with the function list_jobs(xml_text). Use only the standard library of Python and no AI.
- Input: xml_text, the XML of Control-M as text. Each JOB element is a job, also in a folder inside a folder. Output: the markdown as one text (str), the jobs in the order of the XML. Empty lines are free.
- Each job gives three lines. The first one is "## " with the JOBNAME of the job, for example "## MYJOB".
- The second line has the start time, for example "- Schedule: 07:30" when TIMEFROM is 0730. A job without TIMEFROM gives "- Schedule: Not scheduled".
- The third line has the NAME of each INCOND of the job, in the order of the XML, with a comma and a space between them, for example "- Depends on: JOBA, JOBB". A job without INCOND gives "- Depends on: None".
- When the text is empty, is not XML, or has no JOB in it, give a text that starts with ERROR: and the reason. Raise no exception.

### Case 5.1: Two jobs, the second one waits for the first one

Input:

```text
<DEFTABLE>
  <FOLDER FOLDER_NAME="LOANS-DAILY">
    <JOB JOBNAME="LNEXTRACT" TIMEFROM="0130"/>
    <JOB JOBNAME="LNREPORT" TIMEFROM="0245">
      <INCOND NAME="LNEXTRACT"/>
    </JOB>
  </FOLDER>
</DEFTABLE>
```

Expected:

```text
## LNEXTRACT
- Schedule: 01:30
- Depends on: None
## LNREPORT
- Schedule: 02:45
- Depends on: LNEXTRACT
```

### Case 5.2: A job that waits for two jobs

Input:

```text
<DEFTABLE>
  <FOLDER FOLDER_NAME="LOANS-MONTHEND">
    <JOB JOBNAME="LNMONTHEND" TIMEFROM="2315">
      <INCOND NAME="LNINTEREST"/>
      <INCOND NAME="LNCHARGES"/>
    </JOB>
  </FOLDER>
</DEFTABLE>
```

Expected:

```text
## LNMONTHEND
- Schedule: 23:15
- Depends on: LNINTEREST, LNCHARGES
```

### Case 5.3: A job with no schedule

Input:

```text
<DEFTABLE>
  <FOLDER FOLDER_NAME="LOANS-ADHOC">
    <JOB JOBNAME="LNREPAIR">
      <INCOND NAME="LNBACKUP"/>
    </JOB>
  </FOLDER>
</DEFTABLE>
```

Expected:

```text
## LNREPAIR
- Schedule: Not scheduled
- Depends on: LNBACKUP
```

### Case 5.4: Jobs in a folder inside a folder, in the order of the XML

Input:

```text
<DEFTABLE>
  <SMART_FOLDER FOLDER_NAME="LOANS-ALL">
    <JOB JOBNAME="LNZERO" TIMEFROM="0005"/>
    <SUB_FOLDER FOLDER_NAME="LOANS-PRINT">
      <JOB JOBNAME="LNLETTERS"/>
    </SUB_FOLDER>
    <JOB JOBNAME="LNARCHIVE" TIMEFROM="0600"/>
  </SMART_FOLDER>
</DEFTABLE>
```

Expected:

```text
## LNZERO
- Schedule: 00:05
- Depends on: None
## LNLETTERS
- Schedule: Not scheduled
- Depends on: None
## LNARCHIVE
- Schedule: 06:00
- Depends on: None
```

### Case 5.5: A text that is not XML (negative)

Input:

```text
LNEXTRACT runs at half past one
```

Expected:

A text that starts with `ERROR:`. The words after it are free.

### Case 5.6: An XML text that is cut off in the middle (negative)

Input:

```text
<DEFTABLE>
  <FOLDER FOLDER_NAME="LOANS-DAILY">
    <JOB JOBNAME="LNEXTR
```

Expected:

A text that starts with `ERROR:`. The words after it are free.

### Case 5.7: An XML text with no job in it (negative)

Input:

```text
<DEFTABLE><FOLDER FOLDER_NAME="LOANS-EMPTY"/></DEFTABLE>
```

Expected:

A text that starts with `ERROR:`. The words after it are free.

## Number 6: 5 best matches in the vector index

Function `find_matches` in `src/agents/best_match_finder.py`.

**What the AI is told**

- Write one new file, src/agents/best_match_finder.py, with the function find_matches(question, search). Use only the standard library of Python and no AI.
- Input: question, a text, and search, a function that looks in the vector index. search(question) gives a list of dictionaries with the keys text, score and source, in any order and of any length. Call it once, with the question as it is.
- Output: a dictionary with two keys, message and matches. matches is a list of dictionaries with text, score and source, as the search gave them.
- matches has at most 5 pieces, the highest score first. A piece with a score below 0.5 is not good and is left out. Two pieces of the same document both count. message is then an empty text.
- When no piece is good: matches is an empty list and message is "Nothing good was found.", with the full stop.
- When the question is empty or has only spaces: do not call search. matches is an empty list and message starts with ERROR: and the reason.
- When search raises an error: matches is an empty list and message starts with ERROR: and the reason. Raise no exception.

### Case 6.1: Seven good pieces give the 5 best ones, the best one first

Input:

```text
Question: 'How long is a bridging loan?'
The search gives: 0.81  A bridging loan runs 6 months.  (bridging-guide.docx)
The search gives: 0.64  Bridging loans need two valuations.  (valuation-notes.docx)
The search gives: 0.93  The longest bridging loan is 12 months.  (bridging-policy.docx)
The search gives: 0.77  A bridging loan can be renewed once.  (renewal-rules.docx)
The search gives: 0.58  The fee of a bridging loan is fixed.  (fee-table.docx)
The search gives: 0.69  Bridging loans are for home buyers.  (product-list.docx)
The search gives: 0.55  The branch signs each bridging loan.  (branch-manual.docx)
```

Expected:

```text
message: (empty text)
matches 1: 0.93  The longest bridging loan is 12 months.  (bridging-policy.docx)
matches 2: 0.81  A bridging loan runs 6 months.  (bridging-guide.docx)
matches 3: 0.77  A bridging loan can be renewed once.  (renewal-rules.docx)
matches 4: 0.69  Bridging loans are for home buyers.  (product-list.docx)
matches 5: 0.64  Bridging loans need two valuations.  (valuation-notes.docx)
Calls of the search: 1
```

### Case 6.2: Two pieces of the same document both count, and a low score does not

Input:

```text
Question: 'Who approves a car loan?'
The search gives: 0.72  Car loans above the limit go to the credit desk.  (car-loans.docx)
The search gives: 0.12  The canteen opens at noon.  (staff-news.docx)
The search gives: 0.88  The branch head approves a car loan.  (car-loans.docx)
```

Expected:

```text
message: (empty text)
matches 1: 0.88  The branch head approves a car loan.  (car-loans.docx)
matches 2: 0.72  Car loans above the limit go to the credit desk.  (car-loans.docx)
Calls of the search: 1
```

### Case 6.3: A score of exactly 0.5 is good, 0.49 is not

Input:

```text
Question: 'What is a grace period?'
The search gives: 0.49  Grace periods are listed per product.  (grace-old.docx)
The search gives: 0.5  A grace period is 14 days.  (grace-new.docx)
```

Expected:

```text
message: (empty text)
matches 1: 0.5  A grace period is 14 days.  (grace-new.docx)
Calls of the search: 1
```

### Case 6.4: Only pieces with a low score: nothing good was found (negative)

Input:

```text
Question: 'What is the weather in Oslo?'
The search gives: 0.21  The umbrella stand is at the door.  (office-guide.docx)
```

Expected:

```text
message: Nothing good was found.
matches: (empty list)
Calls of the search: 1
```

### Case 6.5: A question of spaces only: an error, and no search (negative)

Input:

```text
Question: '   '
The search gives: 0.99  This piece must never be shown.  (never-shown.docx)
```

Expected:

```text
message: starts with ERROR: (the other words are free)
matches: (empty list)
Calls of the search: 0
```

### Case 6.6: The search stops with an error (negative)

Input:

```text
Question: 'How do I close a loan?'
The search stops with this error: the index is being rebuilt
```

Expected:

```text
message: starts with ERROR: (the other words are free)
matches: (empty list)
Calls of the search: 1
```

## Number 7: Choose the right tool

Function `choose_tool` in `src/agents/tool_chooser.py`.

**What the AI is told**

- Write one new file, src/agents/tool_chooser.py, with the function choose_tool(question, tools, ask_ai). Use only the standard library of Python.
- Input: question, a text. tools, a dictionary with three functions under the names search, cobol_parser and markdown_writer: each one gets the question and gives a text. ask_ai, a function that gets a prompt and gives the answer of the AI as text.
- Output: a dictionary with two keys, tool and answer, both a text.
- Call ask_ai once. The prompt has the question and the three tool names in it, and asks for one tool name or the word none. In the answer of the AI, capitals, spaces around it and a full stop at the end do not count.
- Call the chosen tool once, with the question as it is. tool is its name and answer is the text it gave.
- When the AI says none, or a name that is not one of the three: call no tool. tool is "none", and answer starts with "No tool fits" and names the three tools.
- When the chosen tool raises an error: do not try another one. tool is its name, and answer starts with ERROR: and has the name of the tool and the text of the error in it. Raise no exception.
- When the question is empty: call neither the AI nor a tool. tool is "none", and answer starts with ERROR: and the reason.

### Case 7.1: A question about a COBOL program goes to the parser

Input:

```text
Question: 'Which paragraphs are in LNINQ09?'
The AI answers: 'cobol_parser'
The tool search would give: Three documents name LNINQ09.
The tool cobol_parser would give: LNINQ09 has MAIN-LINE and END-LINE.
The tool markdown_writer would give: # LNINQ09
```

Expected:

```text
tool: cobol_parser
answer: LNINQ09 has MAIN-LINE and END-LINE.
Calls of the AI: 1
Tools called: cobol_parser
```

### Case 7.2: A question about documents goes to the search

Input:

```text
Question: 'Where is the overdraft policy written down?'
The AI answers: 'search'
The tool search would give: It is in overdraft-policy.docx.
The tool cobol_parser would give: There is no program in this question.
The tool markdown_writer would give: # Overdraft
```

Expected:

```text
tool: search
answer: It is in overdraft-policy.docx.
Calls of the AI: 1
Tools called: search
```

### Case 7.3: The AI answers with capitals, spaces and a full stop

Input:

```text
Question: 'Make a table of the three loan types.'
The AI answers: '  Markdown_Writer.\n'
The tool search would give: Nothing about loan types.
The tool cobol_parser would give: Not a COBOL question.
The tool markdown_writer would give: A table with home, car and study loans.
```

Expected:

```text
tool: markdown_writer
answer: A table with home, car and study loans.
Calls of the AI: 1
Tools called: markdown_writer
```

### Case 7.4: No tool fits: nothing is called and the three tools are named (negative)

Input:

```text
Question: 'Can you book a meeting room for Friday?'
The AI answers: 'none'
The tool search would give: Room list from the intranet.
The tool cobol_parser would give: Room is not a program.
The tool markdown_writer would give: # Meeting room
```

Expected:

```text
tool: none
answer: starts with No tool fits (the other words are free), with in it: search, cobol_parser, markdown_writer
Calls of the AI: 1
Tools called: none
```

### Case 7.5: The AI names a tool that does not exist (negative)

Input:

```text
Question: 'Send the loan letter to the printer.'
The AI answers: 'printer_queue'
The tool search would give: The letter is in the archive.
The tool cobol_parser would give: The printer is not a program.
The tool markdown_writer would give: # Loan letter
```

Expected:

```text
tool: none
answer: starts with No tool fits (the other words are free), with in it: search, cobol_parser, markdown_writer
Calls of the AI: 1
Tools called: none
```

### Case 7.6: The chosen tool fails: its name and the reason, and no other tool (negative)

Input:

```text
Question: 'Which programs does LNINQ10 call?'
The AI answers: 'cobol_parser'
The tool search would give: LNINQ10 is in two documents.
The tool cobol_parser would give: an error, source member LNINQ10 is locked
The tool markdown_writer would give: # LNINQ10
```

Expected:

```text
tool: cobol_parser
answer: starts with ERROR: (the other words are free), with in it: cobol_parser, source member LNINQ10 is locked
Calls of the AI: 1
Tools called: cobol_parser
```

### Case 7.7: An empty question: no AI and no tool is called (negative)

Input:

```text
Question: ''
The AI answers: 'search'
The tool search would give: An answer to no question.
The tool cobol_parser would give: An empty program.
The tool markdown_writer would give: # Empty
```

Expected:

```text
tool: none
answer: starts with ERROR: (the other words are free)
Calls of the AI: 0
Tools called: none
```

## Number 10: Control-M job with no dependency

Function `convert_folder` in `src/agents/controlm_to_markdown.py`.

**What the AI is told**

- Change only src/agents/controlm_to_markdown.py. The function convert_folder(xml_text) keeps its name, its input (the XML as text) and its output (the markdown as one text).
- A job without INCOND gives the line "- Depends on: None", and its other lines as every job has them.
- A job with an INCOND gives the same text as today. A job without TIMEFROM gives "- Schedule: Not scheduled", as today.
- A text that is not XML, or an empty text, still raises the ParseError of today.

### Case 10.1: One job with no dependency

Input:

```text
<FOLDER>
  <JOB JOBNAME="CDSTART" TIMEFROM="0415"/>
</FOLDER>
```

Expected:

```text
## CDSTART
- Schedule: 0415
- Depends on: None
```

### Case 10.2: A job with a dependency looks the same as before

Input:

```text
<FOLDER>
  <JOB JOBNAME="CDPOSTING" TIMEFROM="0520">
    <INCOND NAME="CDEXTRACT"/>
  </JOB>
</FOLDER>
```

Expected:

```text
## CDPOSTING
- Schedule: 0520
- Depends on: CDEXTRACT
```

### Case 10.3: Jobs with and without a dependency together, in the order of the XML

Input:

```text
<FOLDER>
  <JOB JOBNAME="CDLOAD" TIMEFROM="0610">
    <INCOND NAME="CDUNLOAD"/>
  </JOB>
  <JOB JOBNAME="CDALONE" TIMEFROM="0635"/>
  <JOB JOBNAME="CDCLOSE" TIMEFROM="0650">
    <INCOND NAME="CDLOAD"/>
  </JOB>
</FOLDER>
```

Expected:

```text
## CDLOAD
- Schedule: 0610
- Depends on: CDUNLOAD
## CDALONE
- Schedule: 0635
- Depends on: None
## CDCLOSE
- Schedule: 0650
- Depends on: CDLOAD
```

### Case 10.4: A job with no dependency and no schedule

Input:

```text
<FOLDER>
  <JOB JOBNAME="CDMANUAL"/>
</FOLDER>
```

Expected:

```text
## CDMANUAL
- Schedule: Not scheduled
- Depends on: None
```

### Case 10.5: A text that is not XML still stops with the same error (negative)

Input:

```text
CDSTART runs at a quarter past four
```

Expected:

The program stops with the error `ParseError`, as it does today.

### Case 10.6: An empty text still stops with the same error (negative)

Input:

```text
(empty)
```

Expected:

The program stops with the error `ParseError`, as it does today.
