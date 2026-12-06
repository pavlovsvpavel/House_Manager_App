"""Excel (.xlsx) export for the two report pages.

The export views subclass the report views and build the sheet from the same
context the page renders — the month/year/status/type filters therefore
always match what the user sees. A signature cannot live in a spreadsheet,
so the sheet always carries a Paid column (even where the page shows the
Signature column instead).
"""
from io import BytesIO

from django.http import HttpResponse
from django.utils.translation import gettext as _
from django.utils.translation import pgettext
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

XLSX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
PAID_CONTEXT = "filter chips: plural, next to Неплатени/Всички"
MONEY_FORMAT = "#,##0.00"
BOLD = Font(bold=True)


def _status_label(selected_is_paid):
    if selected_is_paid == "True":
        return pgettext(PAID_CONTEXT, "Paid")
    if selected_is_paid == "False":
        return _("Unpaid")
    return _("All")


def _yes_no(value):
    return _("Yes") if value else _("No")


def _money(value):
    return float(value or 0)


def _write_meta(ws, rows):
    for label, value in rows:
        ws.append([label, value])
        ws.cell(row=ws.max_row, column=1).font = BOLD


def _write_header(ws, headers):
    ws.append(headers)
    for cell in ws[ws.max_row]:
        cell.font = BOLD


def _write_row(ws, values, money_columns):
    ws.append(values)
    for index in money_columns:
        ws.cell(row=ws.max_row, column=index).number_format = MONEY_FORMAT


def _write_total(ws, values, money_columns):
    ws.append(values)
    for cell in ws[ws.max_row]:
        cell.font = BOLD
    for index in money_columns:
        ws.cell(row=ws.max_row, column=index).number_format = MONEY_FORMAT


def _autosize(ws):
    for column in ws.columns:
        letter = get_column_letter(column[0].column)
        longest = max(
            (len(str(cell.value)) for cell in column if cell.value is not None),
            default=0)
        ws.column_dimensions[letter].width = min(max(longest + 2, 10), 40)


def _file_response(workbook, filename):
    buffer = BytesIO()
    workbook.save(buffer)
    response = HttpResponse(buffer.getvalue(), content_type=XLSX_CONTENT_TYPE)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _filename(prefix, context):
    parts = [prefix]
    if context.get("selected_year"):
        parts.append(str(context["selected_year"]))
    months = context.get("selected_months") or []
    if months:
        parts.append("-".join(months))
    return "-".join(parts) + ".xlsx"


def _house_label(house):
    return f"{house.town}, {house.address}"


def monthly_report_response(context):
    """One sheet: per-client rows, money columns summed by the view (the
    multi-month grouping already happened in get_context_data)."""
    house = context["current_house"]
    rows = sorted(
        context.get("clients_bills") or [],
        key=lambda row: str(row.client.apartment))

    workbook = Workbook()
    ws = workbook.active
    ws.title = _("Monthly bills - reports")

    _write_meta(ws, [
        (_("House"), _house_label(house)),
        (_("Months"), context.get("selected_months_display") or ""),
        (_("Year"), context.get("selected_year") or ""),
        (_("Status"), _status_label(context.get("selected_is_paid"))),
    ])
    ws.append([])

    _write_header(ws, [
        _("Family Name"),
        _("Apartment"),
        _("Unpaid bills, €"),
        _("Monthly bill, €"),
        _("Total, €"),
        _("Paid"),
    ])

    for row in rows:
        _write_row(
            ws,
            [
                row.client.family_name,
                row.client.apartment,
                _money(row.amount_old_debts),
                _money(row.total_amount),
                _money((row.amount_old_debts or 0) + (row.total_amount or 0)),
                _yes_no(row.is_paid),
            ],
            money_columns=(3, 4, 5),
        )

    _write_total(
        ws,
        [
            _("Total"),
            "",
            _money(context.get("unpaid_bills")),
            _money(context.get("clients_bills_total_amount")),
            _money(context.get("amount_for_collection")),
            "",
        ],
        money_columns=(3, 4, 5),
    )

    _autosize(ws)
    return _file_response(
        workbook, _filename("monthly-bills-report", context))


def other_bills_report_response(context):
    house = context["current_house"]
    meta = [
        (_("House"), _house_label(house)),
        (_("Months"), context.get("selected_months_display") or ""),
        (_("Year"), context.get("selected_year") or ""),
        (_("Status"), _status_label(context.get("selected_is_paid"))),
        (_("Type of bill"), context.get("selected_type_of_bill") or ""),
    ]

    workbook = Workbook()
    ws = workbook.active
    ws.title = _("Other bills - reports")

    if "clients_bills" in context:
        bill = context.get("bill")
        if bill is not None and bill.comment:
            meta.append((_("Comment"), bill.comment))

        _write_meta(ws, meta)
        ws.append([])

        _write_header(ws, [
            _("Family Name"),
            _("Apartment"),
            _("Total, €"),
            _("Paid"),
        ])

        rows = sorted(
            context.get("clients_bills") or [],
            key=lambda row: str(row.client.apartment))
        for row in rows:
            _write_row(
                ws,
                [
                    row.client.family_name,
                    row.client.apartment,
                    _money(row.total_amount),
                    _yes_no(row.is_paid),
                ],
                money_columns=(3,),
            )

        _write_total(
            ws,
            [
                _("Total"),
                "",
                _money(context.get("clients_bills_total_amount")),
                "",
            ],
            money_columns=(3,),
        )
    else:
        _write_meta(ws, meta)
        ws.append([])

        _write_header(ws, [_("Comment"), _("Total, €"), _("Paid")])

        for bill in context.get("single_bills") or []:
            _write_row(
                ws,
                [bill.comment, _money(bill.total_amount), _yes_no(bill.is_paid)],
                money_columns=(2,),
            )

        _write_total(
            ws,
            [_("Total"), _money(context.get("calculated_total_amount")), ""],
            money_columns=(2,),
        )

    _autosize(ws)
    return _file_response(
        workbook, _filename("other-bills-report", context))
