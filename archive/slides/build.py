#!/usr/bin/env python3
"""Build the presentation draft, slides/slides.pptx.

The slides follow SCRIPT.md section by section, and the plots are cropped
from paper/figures. Requires python-pptx and Pillow. The script is not put
into the speaker notes: Quick Look on macOS hangs on a file with notes
written by python-pptx.

    python slides/build.py [--font "맑은 고딕"]

The default font exists on macOS only. Pass --font to build for another system.
"""

import argparse
import io
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
FIGURES = ROOT / "paper" / "figures"
OUT = Path(__file__).resolve().parent / "slides.pptx"

FONT = "Apple SD Gothic Neo"
NAVY = RGBColor(0x14, 0x21, 0x3D)
INK = RGBColor(0x22, 0x26, 0x2B)
GRAY = RGBColor(0x6B, 0x72, 0x80)
BLUE = RGBColor(0x00, 0x72, 0xB2)
ORANGE = RGBColor(0xD5, 0x5E, 0x00)
PALE = RGBColor(0xF1, 0xF5, 0xF9)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

WIDTH, HEIGHT = 13.333, 7.5
LEFT = 0.6
INNER = WIDTH - 2 * LEFT


def style(run, size, bold=False, color=INK):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = FONT
    properties = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        element = properties.find(qn(tag))
        if element is None:
            element = properties.makeelement(qn(tag), {})
            properties.append(element)
        element.set("typeface", FONT)


def fill_frame(frame, paragraphs, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=1.15):
    """Write paragraphs into a text frame.

    A paragraph is (text, size, bold, color) or a list of such tuples for
    runs that differ in style.
    """
    frame.word_wrap = True
    frame.vertical_anchor = anchor
    for name in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(frame, name, Inches(0.05))
    for index, item in enumerate(paragraphs):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = align
        paragraph.line_spacing = spacing
        for text, size, bold, color in item if isinstance(item, list) else [item]:
            style(paragraph.add_run(), size, bold, color)
            paragraph.runs[-1].text = text


def text(slide, x, y, w, h, paragraphs, **kwargs):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    fill_frame(box.text_frame, paragraphs, **kwargs)
    return box


def card(slide, x, y, w, h, paragraphs, fill=PALE, **kwargs):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.adjustments[0] = 0.06
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    shape.shadow.inherit = False
    kwargs.setdefault("anchor", MSO_ANCHOR.MIDDLE)
    fill_frame(shape.text_frame, paragraphs, **kwargs)
    for name in ("margin_left", "margin_right"):
        setattr(shape.text_frame, name, Inches(0.25))
    return shape


def arrow(slide, x1, y1, x2, y2, color=NAVY, width=2.0):
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    line.line.color.rgb = color
    line.line.width = Pt(width)
    properties = line.line._get_or_add_ln()
    properties.append(properties.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"}))
    return line


def picture(slide, name, x, y, w, h, crop=(0.0, 1.0)):
    """Place the horizontal slice crop of a figure, fitted inside the box."""
    image = Image.open(FIGURES / name)
    left, right = (round(image.width * edge) for edge in crop)
    image = image.crop((left, 0, right, image.height))
    data = io.BytesIO()
    image.save(data, "PNG")
    data.seek(0)
    scale = min(w / image.width, h / image.height)
    width, height = image.width * scale, image.height * scale
    slide.shapes.add_picture(
        data, Inches(x + (w - width) / 2), Inches(y + (h - height) / 2), Inches(width), Inches(height)
    )


def table(slide, x, y, widths, rows, size=15, row_height=0.5, left=False):
    """Add a table. Body cells are centered, or left-aligned for prose (left=True)."""
    shape = slide.shapes.add_table(
        len(rows), len(widths), Inches(x), Inches(y), Inches(sum(widths)), Inches(row_height * len(rows))
    )
    grid = shape.table
    grid.horz_banding = False
    for index, width in enumerate(widths):
        grid.columns[index].width = Inches(width)
    for r, row in enumerate(rows):
        grid.rows[r].height = Inches(row_height)
        for c, value in enumerate(row):
            cell = grid.cell(r, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY if r == 0 else (PALE if r % 2 == 0 else WHITE)
            color = WHITE if r == 0 else INK
            fill_frame(
                cell.text_frame,
                [(value, size, r == 0 or c == 0, color)],
                align=PP_ALIGN.LEFT if c == 0 or (left and r > 0) else PP_ALIGN.CENTER,
                spacing=1.0,
            )
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = cell.margin_right = Inches(0.15)
    return grid


class Deck:
    def __init__(self):
        self.presentation = Presentation()
        self.presentation.slide_width = Inches(WIDTH)
        self.presentation.slide_height = Inches(HEIGHT)

    def slide(self, title, tag=None, footnote=None, title_size=30):
        slide = self.presentation.slides.add_slide(self.presentation.slide_layouts[6])
        number = len(self.presentation.slides)
        if tag:
            text(slide, LEFT, 0.42, INNER, 0.35, [(tag, 14, True, BLUE)])
        text(slide, LEFT, 0.75, INNER, 0.8, [(title, title_size, True, NAVY)], anchor=MSO_ANCHOR.MIDDLE)
        if footnote:
            text(slide, LEFT, 6.85, INNER - 0.8, 0.4, [(footnote, 11, False, GRAY)], anchor=MSO_ANCHOR.MIDDLE)
        text(slide, WIDTH - LEFT - 0.6, 6.85, 0.6, 0.4, [(str(number), 11, False, GRAY)],
             align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
        return slide


def build():
    deck = Deck()

    # 1. What we did
    s = deck.slide(
        "QUIC 구현체·환경에 따른 threshold signing과 handshake 지연 trade-off 최적화",
        tag="빅데이터처리 term project",
        title_size=25,
    )
    text(s, LEFT, 1.75, INNER, 0.9, [
        ("QUIC 서버의 인증서 개인키를 여러 서버에 나누어 보관하는 서명 시스템을 만들고,", 20, False, INK),
        ("요청이 몰릴 때의 지연과 처리율을 재서 개선했다.", 20, False, INK),
    ])
    picture(s, "system.png", LEFT, 2.9, 6.6, 3.6)
    text(s, 7.7, 2.95, 5.0, 0.4, [("나누면 생기는 overhead 세 가지", 16, True, GRAY)])
    for index, (name, detail) in enumerate([
        ("통신", "서명마다 signer와 왕복"),
        ("동기화", "lock 하나를 모두가 기다림"),
        ("load imbalance", "요청이 한쪽으로 몰림"),
    ]):
        card(s, 7.7, 3.45 + index * 1.02, 5.0, 0.88, [[(name + "   ", 20, True, BLUE), (detail, 16, False, INK)]])

    # 2. Why
    s = deck.slide("키를 나누면 서명 하나가 분산 작업이 된다", tag="왜 했는가")
    columns = [
        ("문제", ORANGE, ["개인키가 연결을 받는", "모든 서버에 있다", "", "한 대 침해 = 키 유출"]),
        ("해법", BLUE, ["threshold signature (t, n)", "n대 가운데 t대가 협력해야 서명", "", "완전한 키를 가진 서버가 없다"]),
        ("대가", NAVY, ["연결마다 signer와", "메시지를 주고받는다", "", "요청이 몰리면 signer가 병목"]),
    ]
    for index, (name, color, lines) in enumerate(columns):
        x = LEFT + index * 4.12
        card(s, x, 2.0, 3.9, 0.8, [(name, 24, True, WHITE)], fill=color, align=PP_ALIGN.CENTER)
        card(s, x, 2.95, 3.9, 3.2, [(line, 19, i == 3, INK) for i, line in enumerate(lines)], align=PP_ALIGN.CENTER)
    for index in range(2):
        arrow(s, LEFT + 3.92 + index * 4.12, 4.55, LEFT + 4.1 + index * 4.12, 4.55, GRAY, 2.5)

    # 3. QUIC
    s = deck.slide(
        "서버는 handshake마다 인증서 개인키로 한 번 서명한다",
        tag="QUIC",
        footnote="QUIC: HTTP/3의 전송 프로토콜. UDP 위에서 연결 수립과 TLS 1.3 협상을 왕복 한 번에 끝낸다.",
    )
    client, server = 2.3, 8.3
    for x, name in ((client, "client"), (server, "QUIC 서버")):
        card(s, x - 1.1, 1.95, 2.2, 0.65, [(name, 18, True, WHITE)], fill=NAVY, align=PP_ALIGN.CENTER)
        line = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x), Inches(2.6), Inches(x), Inches(6.4))
        line.line.color.rgb = GRAY
        line.line.width = Pt(1.5)
    messages = [
        (3.45, client, server, [("ClientHello", 17, False, INK)]),
        (4.55, server, client, [
            ("ServerHello · Certificate · ", 17, False, INK),
            ("CertificateVerify", 17, True, ORANGE),
            (" · Finished", 17, False, INK),
        ]),
        (5.65, client, server, [("Finished", 17, False, INK)]),
    ]
    for y, start, end, label in messages:
        arrow(s, start, y, end, y)
        text(s, client, y - 0.5, server - client, 0.45, [label], align=PP_ALIGN.CENTER)
    card(s, 9.75, 3.75, 3.0, 1.9, [
        ("CertificateVerify", 18, True, ORANGE),
        ("인증서 개인키로 만드는 서명", 15, False, INK),
        ("이 서명을 threshold", 15, True, INK),
        ("signature로 바꿨다", 15, True, INK),
    ], align=PP_ALIGN.CENTER)

    # 4. Objective
    s = deck.slide("지연의 p99를 낮추고 버티는 rate를 높인다", tag="최적화하려는 것")
    table(s, LEFT, 2.0, [2.6, INNER - 2.6], [
        ["항목", "내용"],
        ["목표", "handshake 시간의 p99 ↓      버티는 rate ↑"],
        ["제약", "한 지역이 침해되어도 키가 안전      한 지역이 멈춰도 서명 가능"],
        ["바꿀 수 있는 것", "signer의 배치와 수 · t · 선택 정책 · signer의 CPU와 process 수"],
        ["비용", "signer의 계산량"],
    ], size=18, row_height=0.85, left=True)

    # 5. Design
    s = deck.slide(
        "host 한 대 안에서 구성 요소를 CPU에 고정하고 잰다",
        tag="실험 설계",
        footnote="지연(7.1~7.3)과 처리율(7.4~7.6)은 서로 다른 host에서 쟀고, 두 host의 수치는 비교하지 않는다.",
    )
    picture(s, "system.png", LEFT, 2.0, 5.6, 4.2)
    table(s, 6.5, 2.0, [1.7, 4.5], [
        ["구분", "내용"],
        ["지표", "서명 지연 · handshake 시간(중앙값, p99)\n버티는 rate · speedup · efficiency"],
        ["QUIC 서버", "quic-go · aioquic · quiche · s2n-quic"],
        ["서명 방식", "FROST · threshold RSA · threshold ECDSA"],
        ["분산 구성", "배치 5가지 · t = 2, 3, 4 · signer 3, 5, 7대"],
        ["signer 한 대", "CPU 1, 2, 4개 · process 1개 또는 CPU마다"],
    ], size=14, row_height=0.7, left=True)

    # 6. Process
    s = deck.slide(
        "네 단계로 범위를 넓혔다",
        tag="실험 과정",
        footnote="예측과 판정 기준을 측정 전에 기록하고, 결과가 다르면 틀렸다고 적었다.",
    )
    stages = [
        ("1  지연 주입", "정해진 시간만큼 대기", "QUIC 구현체의 동작"),
        ("2  실제 signer", "서명 방식 3종", "서명 지연의 분해"),
        ("3  배치와 정책", "264개 조건, 5회 반복", "꼬리 지연"),
        ("4  처리율", "rate를 올려 가며 측정", "signer 수와 CPU 수의 scaling"),
    ]
    for index, (name, how, what) in enumerate(stages):
        x = LEFT + index * 3.08
        card(s, x, 2.6, 2.75, 2.4, [
            (name, 21, True, BLUE),
            ("", 8, False, INK),
            (how, 15, False, INK),
            (what, 15, True, INK),
        ], align=PP_ALIGN.CENTER)
        if index < 3:
            arrow(s, x + 2.78, 3.8, x + 3.05, 3.8, GRAY, 2.5)

    # 7. 7.1 additivity
    s = deck.slide(
        "handshake 시간 = 원래 시간 + 서명 지연",
        tag="7.1  통신 overhead",
        footnote="왼쪽: 주입한 지연 1~1,200 ms, 126개 조건의 중앙값. 표: (3, 5) 구성, signer 왕복 5 ms, 손실 없음.",
    )
    picture(s, "additivity.png", LEFT, 1.85, 6.3, 4.3, crop=(0.0, 0.535))
    text(s, LEFT, 6.2, 6.3, 0.45, [("126개 조건 모두 오차 1 ms 이내", 17, True, BLUE)], align=PP_ALIGN.CENTER)
    table(s, 7.2, 2.2, [2.5, 1.7, 1.33], [
        ["서명 방식", "서명 지연", "브라우저"],
        ["FROST", "5.5 ms", "안 됨"],
        ["threshold RSA", "10.3~12.2 ms", "됨"],
        ["threshold ECDSA", "41.0 ms", "미확인"],
    ], size=15, row_height=0.62)
    text(s, 7.2, 4.95, 5.53, 0.9, [
        ("서명 지연은 signer까지의 왕복이 정한다.", 16, False, INK),
        ("브라우저가 접속하는 서비스는 threshold RSA.", 16, True, INK),
    ])

    # 8. 7.2 concurrency
    s = deck.slide(
        "한 번에 하나만 진행되면 요청이 몰릴 때 멈춘다",
        tag="7.2  동기화 · coarse-grained lock",
        footnote="동시 handshake 100개, 주입한 지연 50 ms, 중앙값.",
    )
    picture(s, "concurrency.png", LEFT, 1.85, 6.6, 4.8, crop=(0.0, 0.5))
    card(s, 7.6, 2.2, 5.1, 1.9, [
        ("aioquic", 17, True, ORANGE),
        ("약 3.2초", 40, True, ORANGE),
        ("event loop 하나가 서명을 기다리며 멈춘다", 14, False, INK),
    ], align=PP_ALIGN.CENTER)
    card(s, 7.6, 4.3, 5.1, 1.9, [
        ("quic-go · quiche · s2n-quic", 17, True, BLUE),
        ("약 73 ms", 40, True, BLUE),
        ("서명을 기다리는 동안 다른 연결을 처리한다", 14, False, INK),
    ], align=PP_ALIGN.CENTER)

    # 9. 7.3 hedge
    s = deck.slide(
        "여유 signer에 함께 요청하면 꼬리 지연이 62% 줄어든다",
        tag="7.3  꼬리 지연 · replication과 quorum",
        footnote="FROST, t = 3, 배치 2-2-1, signer 링크 손실 2%, 5회 반복. 버티는 rate는 다른 host에서 손실 없이 잰 값.",
    )
    text(s, LEFT, 1.8, 6.4, 0.4, [("서명 지연 p99 (ms)", 16, True, GRAY)])
    data = CategoryChartData()
    data.categories = ["가까운 3대만", "hedge 4대", "hedge 5대"]
    data.add_series("서명 지연 p99", (70.7, 28.6, 26.5))
    chart = s.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(LEFT), Inches(2.2), Inches(6.4), Inches(4.4), data
    ).chart
    chart.has_legend = False
    chart.has_title = False
    chart.font.size = Pt(16)
    chart.font.name = FONT
    chart.value_axis.visible = False
    chart.value_axis.has_major_gridlines = False
    chart.value_axis.minimum_scale = 0
    chart.category_axis.format.line.color.rgb = GRAY
    plot = chart.plots[0]
    plot.gap_width = 70
    plot.has_data_labels = True
    plot.data_labels.number_format = "0.0"
    plot.data_labels.number_format_is_linked = False
    plot.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    plot.data_labels.font.size = Pt(22)
    plot.data_labels.font.bold = True
    for index, color in enumerate((ORANGE, BLUE, BLUE)):
        point = plot.series[0].points[index]
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = color
    text(s, 7.5, 1.8, 5.2, 0.4, [("대가 (hedge 5대)", 16, True, GRAY)])
    card(s, 7.5, 2.25, 5.2, 1.35, [
        ("부분 서명 계산", 15, False, INK),
        ("서명당 3개 → 30개", 26, True, ORANGE),
    ], align=PP_ALIGN.CENTER)
    card(s, 7.5, 3.75, 5.2, 1.35, [
        ("버티는 handshake rate", 15, False, INK),
        ("초당 5,661 → 1,119개 (1/5)", 26, True, ORANGE),
    ], align=PP_ALIGN.CENTER)
    card(s, 7.5, 5.25, 5.2, 1.35, [
        ("threshold RSA에서는", 15, False, INK),
        ("89.6 → 26~32 ms, 계산 5개", 24, True, BLUE),
    ], align=PP_ALIGN.CENTER)

    # 10. 7.3 failure
    s = deck.slide(
        "signer 한 대가 멈추면",
        tag="7.3  꼬리 지연 · 장애",
        footnote="15초에 signer 한 대를 종료. 이후에 시작한 handshake 500개. 가로축: handshake 시작 시각(초).",
    )
    picture(s, "events.png", LEFT, 1.85, 7.2, 4.8, crop=(0.0, 0.52))
    card(s, 8.2, 2.2, 4.5, 1.9, [
        ("가까운 3대만 (fastest)", 17, True, ORANGE),
        ("전부 실패", 38, True, ORANGE),
    ], align=PP_ALIGN.CENTER)
    card(s, 8.2, 4.3, 4.5, 1.9, [
        ("hedge", 17, True, BLUE),
        ("전부 성공", 38, True, BLUE),
    ], align=PP_ALIGN.CENTER)

    # 11. 7.4 load
    s = deck.slide(
        "밀린 요청을 보고 고르면 signer 수만큼 처리율이 는다",
        tag="7.4  load imbalance · load balancing",
        footnote="threshold RSA, t = 3, signer 왕복 5 ms, 손실 없음. fastest와 first: 지금까지의 정책, load: 새 정책.",
    )
    picture(s, "load.png", LEFT, 1.85, 6.2, 4.8, crop=(0.0, 0.5))
    table(s, 7.0, 2.0, [1.0, 1.85, 1.3, 1.58], [
        ["signer", "지금까지의 정책", "load 정책", "efficiency"],
        ["3대", "260~270", "260~270", "1"],
        ["5대", "241~243", "425", "0.94~0.98"],
        ["7대", "241~243", "590", "0.94~0.98"],
    ], size=15, row_height=0.6)
    text(s, 7.0, 4.45, 5.73, 0.35, [("버티는 handshake rate (초당)", 13, False, GRAY)])
    card(s, 7.0, 5.0, 5.73, 1.5, [
        ("점수 = 왕복 시간 + 밀린 요청의 처리 시간", 18, True, BLUE),
        ("점수가 가장 작은 signer를 고른다 (Mooncake의 node 선택과 같은 꼴)", 13, False, INK),
    ], align=PP_ALIGN.CENTER)

    # 12. 7.5 lock
    s = deck.slide(
        "lock 하나가 병목이었고, process로 나누어 speedup 1.05 → 3.73",
        tag="7.5  동기화 · strong scaling",
        footnote="5회 평균. signer 2대, t = 2. threshold RSA는 handshake rate, FROST는 서명 rate. "
                 "process 하나일 때 lock 점유율 1.00~1.02.",
    )
    picture(s, "scaling.png", LEFT, 1.85, 5.8, 4.8, crop=(0.0, 0.5))
    table(s, 6.6, 2.0, [2.2, 0.93, 1.0, 1.05, 0.95], [
        ["signer 한 대 (초당)", "CPU 1", "CPU 2", "CPU 4", "S(4)"],
        ["threshold RSA", "261", "513", "990", "3.79"],
        ["FROST, process 하나", "7,091", "7,422", "7,422", "1.05"],
        ["FROST, process 분할", "7,091", "14,042", "26,432", "3.73"],
    ], size=13, row_height=0.6)
    text(s, 6.6, 4.45, 6.13, 0.35, [
        ("S(4): CPU 4개의 speedup (efficiency 0.95, 0.26, 0.93). 분할: CPU마다 process 하나", 12, False, GRAY),
    ])
    card(s, 6.6, 5.0, 6.13, 1.5, [
        ("FROST library가 thread에 안전하지 않다", 17, True, ORANGE),
        ("호출 전체를 lock 하나로 감쌌다 → thread 대신 process로 나눈다", 13, False, INK),
    ], align=PP_ALIGN.CENTER)

    # 13. 7.6 pool
    s = deck.slide(
        "한 번에 채우는 양이 꼬리 지연을 정한다",
        tag="7.6  미리 계산해 두기 · granularity",
        footnote="FROST (3, 5), 서명 100개를 한꺼번에 시작하는 묶음 30회, 서명 지연 p99. 값이 모자란 서명은 세 경우 모두 0%.",
    )
    cases = [
        ("pool 256개", "한 번에 64개", "39.4~40.7 ms", BLUE),
        ("pool 4,096개", "한 번에 1,024개", "85.8~87.3 ms", ORANGE),
        ("pool 4,096개", "한 번에 64개", "40.2~40.9 ms", BLUE),
    ]
    for index, (pool, refill, value, color) in enumerate(cases):
        x = LEFT + index * 4.12
        card(s, x, 2.1, 3.9, 3.1, [
            (pool, 20, True, INK),
            (refill, 20, True, color),
            ("", 8, False, INK),
            (value, 32, True, color),
        ], align=PP_ALIGN.CENTER)
    text(s, LEFT, 5.55, INNER, 0.9, [
        ("채우는 동안 signer가 lock을 쥔다. pool을 키우는 것보다 채우는 단위를 줄이는 것이 맞았다.", 18, False, INK),
    ], align=PP_ALIGN.CENTER)

    # 14. Conclusion
    s = deck.slide(
        "overhead 세 가지를 재고 줄였다",
        tag="결론",
        footnote="한계: 모든 측정을 host 한 대 안에서 했다. 실제 광역망에서는 수치가 달라질 수 있다.",
    )
    table(s, LEFT, 1.9, [2.6, INNER - 2.6], [
        ["overhead", "결과"],
        ["통신", "handshake는 서명 지연만큼만 느려진다\n꼬리 지연은 hedge로 62% 감소 (대가: 계산 10배, 버티는 rate 1/5)"],
        ["load imbalance", "밀린 요청을 보고 고르면 signer 3 → 7대에서 초당 약 270 → 590개 (efficiency 0.94 이상)"],
        ["동기화", "lock 하나가 병목인 FROST signer를 process로 나누어 speedup 1.05 → 3.73"],
    ], size=17, row_height=0.82, left=True)
    card(s, LEFT, 5.4, INNER, 1.2, [
        [("권하는 구성   ", 18, True, BLUE),
         ("signer 5대 · 3개 지역 · t = 3 · 배치 2-2-1   |   브라우저가 접속하는 서비스에는 threshold RSA", 17, False, INK)],
    ], align=PP_ALIGN.CENTER)

    deck.presentation.save(OUT)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(deck.presentation.slides)} slides)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--font", default=FONT, help="typeface for all text (default: %(default)s)")
    FONT = parser.parse_args().font
    build()
