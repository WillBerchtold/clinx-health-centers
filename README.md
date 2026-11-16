# clinx-health-centers

Public federal records about health centers, turned into small tables that say where every value came from.

It has three parts. Each reads files a federal agency already offers for download, keeps only the fields on a written list, and writes plain CSV and JSON.

| Part | What it reads | What it writes |
|---|---|---|
| `records` | HRSA's Uniform Data System workbooks, one a year | What each health center reported: patients, services, staff, costs and revenue, each value with its table, line and column |
| `funding` | Grants.gov and the Federal Register | HRSA's forecast and open funding opportunities, and federal documents with a comment deadline, by date |
| `areas` | HRSA's daily files of shortage areas, underserved areas and health center sites | A small dated copy of each file, and a list of what changed since the copy before |

The sections below are filled in as each part is finished.
