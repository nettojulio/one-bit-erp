"""PDF interno a partir do snapshot autorizado da venda; sem efeitos comerciais."""
from io import BytesIO
from pathlib import Path
from threading import Lock
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether

from erp.core.errors import ServiceError
from erp.core.formatting import BRAND_NAME, COMPANY_NAME, format_decimal, format_date

_FONT_LOCK = Lock()


def _fonts():
    with _FONT_LOCK:
        if 'OneBit' not in pdfmetrics.getRegisteredFontNames():
            fonts = Path(reportlab.__file__).parent / 'fonts'
            pdfmetrics.registerFont(TTFont('OneBit',str(fonts/'Vera.ttf')))
            pdfmetrics.registerFont(TTFont('OneBitBold',str(fonts/'VeraBd.ttf')))


def build_receipt_pdf(detail):
    sale = detail['sale']
    if sale['confirmed_at'] is None:
        raise ServiceError('Confirme a venda para emitir o comprovante interno.')
    _fonts()
    output = BytesIO()
    navy,teal = colors.HexColor('#142033'),colors.HexColor('#62e3d3')
    body = ParagraphStyle('Body',fontName='OneBit',fontSize=9,leading=13,spaceAfter=5,splitLongWords=True)
    bold = ParagraphStyle('Bold',parent=body,fontName='OneBitBold')
    small = ParagraphStyle('Small',parent=body,fontSize=8,leading=11)
    title = ParagraphStyle('Title',parent=bold,fontSize=23,leading=28,textColor=navy)
    right = ParagraphStyle('Right',parent=body,alignment=TA_RIGHT)
    cell = ParagraphStyle('Cell',parent=body,fontSize=8,leading=11,spaceAfter=0)
    def text(value,style=body):
        return Paragraph(escape(' '.join(str(value).split())),style)
    statuses = {'CONFIRMED':'Confirmada','DELIVERED':'Entregue','CANCELLED':'Cancelada'}
    story = [text(BRAND_NAME,title),text(COMPANY_NAME,small),Spacer(1,4*mm),
             text('COMPROVANTE INTERNO DE VENDA',bold),
             text('SEM VALOR FISCAL - NÃO COMPROVA PAGAMENTO',bold),Spacer(1,3*mm),
             text(f"Venda #{sale['id']} | Situação: {statuses[sale['status']]}",bold),
             text(f"Cliente: {sale['customer_name']}"),
             text(f"Confirmação: {format_date(sale['confirmed_on'])} | Vencimento: {format_date(sale['due_on'])}"),
             text('Tipo: PC com montagem' if sale['kind'] == 'ASSEMBLY' else 'Tipo: Componentes')]
    if detail.get('title'):
        financial = {'OPEN':'Aberto','SETTLED':'Liquidado','CANCELLED':'Cancelado'}[detail['title']['status']]
        story.append(text(f"Título financeiro #{detail['title']['id']}: {financial}. Consulte o histórico financeiro para pagamentos e estornos.",small))
    if sale['status'] == 'CANCELLED':
        story.extend([text('VENDA CANCELADA',bold),text(f"Justificativa: {sale['cancel_reason']}")])
    story.append(Spacer(1,4*mm))
    rows = [[text(label,bold) for label in ('Produto / SKU / Local','Qtd.','Unitário (R$)','Subtotal (R$)')]]
    for item in detail['items']:
        rows.append([text(f"{item['product_name']} | SKU: {item['product_sku']} | Local: {item['location_name']}",cell),
                     text(item['quantity'],cell),text(format_decimal(item['unit_price']),cell),text(format_decimal(item['line_total']),cell)])
    table = Table(rows,colWidths=[99*mm,14*mm,30*mm,31*mm],repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),teal),('VALIGN',(0,0),(-1,-1),'TOP'),
                              ('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),
                              ('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),
                              ('LINEBELOW',(0,0),(-1,0),0.7,navy),
                              ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f0f4f8')])]))
    story.append(table)
    totals = [Spacer(1,4*mm)]
    if sale['kind'] == 'ASSEMBLY':
        totals.append(text(f"Serviço de montagem: R$ {format_decimal(sale['service_fee'])}",right))
    totals.extend([text(f"TOTAL: R$ {format_decimal(sale['total'])}",ParagraphStyle('Total',parent=right,fontName='OneBitBold',fontSize=14,leading=20)),
                   text('Valores e identificação dos itens preservam os dados registrados na venda. Este documento não substitui nota fiscal nem recibo de pagamento.',small)])
    story.append(KeepTogether(totals))
    def footer(canvas,document):
        canvas.saveState()
        canvas.setStrokeColor(teal)
        canvas.line(18*mm,17*mm,192*mm,17*mm)
        canvas.setFont('OneBit',7)
        canvas.setFillColor(navy)
        canvas.drawString(18*mm,12*mm,f"One Bit | Venda #{sale['id']} | {statuses[sale['status']]}")
        canvas.drawString(18*mm,8*mm,'SEM VALOR FISCAL - NÃO COMPROVA PAGAMENTO')
        canvas.drawRightString(192*mm,12*mm,f'Página {document.page}')
        canvas.restoreState()
    SimpleDocTemplate(output,pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=18*mm,bottomMargin=24*mm,
                      title=f"One Bit - Venda {sale['id']}",author=BRAND_NAME).build(story,onFirstPage=footer,onLaterPages=footer)
    return output.getvalue()
