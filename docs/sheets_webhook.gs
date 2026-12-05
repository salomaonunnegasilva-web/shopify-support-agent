/**
 * Google Apps Script web app that appends ops-log rows to a Google Sheet.
 *
 * 1. Create a Sheet, then Extensions > Apps Script, and paste this file.
 * 2. Deploy > New deployment > Web app. Execute as: Me. Who has access: Anyone with the link.
 * 3. Put the web app URL in SHEETS_WEBHOOK_URL.
 *
 * The URL is the only secret here, so keep it out of public repos.
 */
const COLUMNS = [
  "logged_at", "ticket_id", "from_email", "category", "priority", "sentiment", "order_number",
  "status", "route", "flags", "edited_by_human", "agent_seconds", "estimated_cost_usd", "summary",
];

function doPost(e) {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
  if (sheet.getLastRow() === 0) sheet.appendRow(COLUMNS);
  const row = JSON.parse(e.postData.contents);
  sheet.appendRow(COLUMNS.map((c) => row[c] ?? ""));
  return ContentService.createTextOutput(JSON.stringify({ ok: true })).setMimeType(ContentService.MimeType.JSON);
}
