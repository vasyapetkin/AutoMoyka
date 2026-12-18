# -*- coding: utf-8 -*-
"""Элементы семи форм. Размеры и подписи соответствуют рисункам 4–10 ТЗ."""

from PyQt6.QtCore import Qt, QRect, QPoint
from PyQt6.QtGui import QPainter, QColor, QPen, QFont, QBrush, QPixmap, QPolygon
from PyQt6.QtWidgets import (
    QWidget,
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QStyle,
    QSizePolicy,
    QComboBox,
    QScrollArea,
)

KRASNYY = "#fca5a5"
TEKST = "#f1f5f9"
STILI = """
QWidget {font-family:"Segoe UI";font-size:15px;color:#f1f5f9;background:#0f172a;}
QLabel, #Card .QWidget, #Card QScrollArea, #Boxes, #Boxes .QWidget {background:transparent;}
#Shell {border:3px solid #334155;}
#WindowBar {border-bottom:3px solid #334155;}
#Header {background:#1e293b;border-bottom:2px solid #334155;}
#HeaderTitle {font-weight:900;font-size:21px;color:#93c5fd;}
#HeaderUser, #Strong {font-weight:700;}
#Card {background:#1e293b;border:2px solid #475569;border-radius:8px;}
#CardTitle {color:#93c5fd;font-weight:700;font-size:13px;letter-spacing:0.6px;}
#Big {font-weight:900;font-size:28px;}
#Balance {font-weight:900;font-size:34px;color:#93c5fd;}
#Value {font-weight:900;font-size:22px;}
#BoxNumber {font-weight:900;font-size:24px;}
#Shift {font-weight:700;font-size:17px;}
#Kpi {font-weight:900;font-size:18px;color:#93c5fd;}
#Caption {font-size:13px;color:#cbd5e1;}
#Muted {color:#cbd5e1;font-size:14px;}
#Huge {font-weight:900;font-size:38px;}
QPushButton {background:#1e293b;border:2px solid #64748b;border-radius:7px;padding:0 12px;
             font-size:15px;font-weight:700;min-height:38px;max-height:38px;}
QPushButton:hover, QComboBox:hover, QLineEdit:hover, QDateEdit:hover, QDoubleSpinBox:hover {background:#334155;border-color:#93c5fd;}
QPushButton:pressed {background:#1e40af;}
QPushButton:disabled {color:#94a3b8;border-color:#475569;}
#RoleButton {min-height:32px;max-height:32px;padding:0 14px;}
#RoleButton::menu-indicator {image:none;width:0px;}
#Close {border:none;min-height:28px;max-height:28px;padding:0;}
#Primary, #StartButton, #FinishButton, #Segment:checked {background:#2563eb;color:#fff;border-color:#60a5fa;}
#Primary:hover, #StartButton:hover, #FinishButton:hover, #Segment:checked:hover {background:#1d4ed8;border-color:#bfdbfe;}
#Primary:disabled, #StartButton:disabled {background:#334155;color:#cbd5e1;border-color:#475569;}
#StartButton,#FinishButton,#PauseButton {min-height:56px;max-height:56px;font-size:19px;
                                      padding:0 10px;letter-spacing:1px;}
#Segment {padding:0 6px;}
#Segment[side="left"] {border-top-right-radius:0;border-bottom-right-radius:0;border-right-width:1px;}
#Segment[side="right"] {border-top-left-radius:0;border-bottom-left-radius:0;border-left-width:1px;}
#PayButton {padding:0 6px;}
QLineEdit,QComboBox,QDateEdit,QDoubleSpinBox {border:2px solid #64748b;border-radius:5px;
           min-height:38px;max-height:38px;padding:0 10px;font-size:16px;selection-background-color:#1d4ed8;selection-color:#fff;}
#Warning {color:#fca5a5;font-family:"Segoe UI","Segoe UI Symbol";font-weight:700;font-size:14px;}
#SumText {font-size:16px;}
#SumAmount {font-weight:700;font-size:22px;color:#93c5fd;}
#Primary {padding:0 14px;}
#BigInput {min-height:46px;max-height:46px;font-size:18px;}
QComboBox::drop-down {width:23px;border:none;}
QComboBox QAbstractItemView, QMenu {border:2px solid #64748b;selection-background-color:#1d4ed8;selection-color:#fff;}
QLineEdit:focus,QComboBox:focus,QDateEdit:focus,QDoubleSpinBox:focus,QPushButton:focus {border-color:#93c5fd;}
QMenu::item {padding:8px 16px;}
QMenu::item:selected {background:#1d4ed8;}
QMenu {border-radius:6px;}
QTableWidget::item:hover:!selected {background:#334155;}
QDoubleSpinBox::up-button,QDoubleSpinBox::down-button,QDateEdit::up-button,QDateEdit::down-button {width:0px;}
QTableWidget {border:1px solid #64748b;gridline-color:#475569;font-size:14px;
              selection-background-color:#1e40af;selection-color:#fff;}
QTableWidget::item {padding:0 5px;}
QHeaderView::section {background:#334155;border:none;border-right:2px solid #475569;
          border-bottom:2px solid #475569;padding:0 6px;font-size:14px;font-weight:700;}
QTabWidget::pane {border:none;border-top:2px solid #475569;}
QTabBar::tab {padding:8px 20px;color:#cbd5e1;border:2px solid transparent;border-bottom:none;}
QTabBar::tab:selected {border-color:#60a5fa;border-top-left-radius:7px;border-top-right-radius:7px;
                       background:#1e3a8a;color:#fff;font-weight:700;}
QTabBar::tab:hover {background:#334155;}
QScrollBar:vertical {background:#0f172a;width:10px;border:2px solid #475569;border-radius:5px;}
QScrollBar::handle:vertical {background:#93c5fd;border-radius:2px;min-height:24px;margin:2px 1px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
"""


def nadpis(tekst, imya=None, cvet=None):
    metka = QLabel(tekst)
    if imya:
        metka.setObjectName(imya)
    if cvet:
        metka.setStyleSheet(f"color: {cvet};")
    return metka


def kartochka(zagolovok=None):
    blok = QFrame()
    blok.setObjectName("Card")
    razmetka = QVBoxLayout(blok)
    razmetka.setContentsMargins(18, 16, 18, 16)
    razmetka.setSpacing(10)
    if zagolovok:
        razmetka.addWidget(nadpis(zagolovok.upper(), "CardTitle"))
    return blok, razmetka


def pokazatel(zagolovok, znachenie, cvet=TEKST):
    blok, razmetka = kartochka()
    razmetka.setContentsMargins(14, 9, 14, 9)
    razmetka.setSpacing(2)
    razmetka.addWidget(nadpis(zagolovok, "Caption"))
    metka_chisla = nadpis(znachenie, "Kpi")
    metka_chisla.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    razmetka.addWidget(metka_chisla)
    blok.setFixedHeight(68)
    blok.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    return blok, metka_chisla


def risovat_strelku(element):
    kist = QPainter(element)
    kist.setRenderHint(QPainter.RenderHint.Antialiasing)
    x, y = element.width() - 17, element.height() // 2
    kist.setPen(Qt.PenStyle.NoPen)
    kist.setBrush(QColor("#e2e8f0"))
    kist.drawPolygon(QPolygon([QPoint(x - 5, y - 2), QPoint(x + 5, y - 2), QPoint(x, y + 4)]))


class SpisokProgramm(QScrollArea):
    """Список растёт вместе с окном. Прокрутка нужна, если кнопки уже не помещаются."""

    def setWidget(self, spisok):
        # Пока все кнопки помещаются, Qt распределяет высоту поровну.
        # В длинном списке шаг прокрутки равен высоте строки с отступом.
        spisok.layout().setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinAndMaxSize)
        super().setWidget(spisok)
        self.verticalScrollBar().setSingleStep(40)


class KnopkaRoli(QPushButton):
    def paintEvent(self, sobytie):
        super().paintEvent(sobytie)
        risovat_strelku(self)


class VyborMateriala(QComboBox):
    def paintEvent(self, sobytie):
        super().paintEvent(sobytie)
        risovat_strelku(self)


class KnopkaZakrytiya(QPushButton):
    def paintEvent(self, sobytie):
        kist = QPainter(self)
        kist.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse():
            kist.fillRect(self.rect(), QColor("#991b1b"))
        kist.setPen(QPen(QColor("#e2e8f0"), 2.4))
        x, y = self.width() // 2, self.height() // 2
        kist.drawLine(x - 8, y - 8, x + 8, y + 8)
        kist.drawLine(x + 8, y - 8, x - 8, y + 8)


class Zagolovok(QFrame):
    def mousePressEvent(self, sobytie):
        if sobytie.button() == Qt.MouseButton.LeftButton:
            self.window().windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, sobytie):
        okno = self.window()
        if okno.minimumSize() != okno.maximumSize():
            if okno.isMaximized():
                okno.showNormal()
            else:
                okno.showMaximized()


def ramka_okna(okno, zagolovok):
    okno.setWindowFlag(Qt.WindowType.FramelessWindowHint)
    okno.setWindowTitle(zagolovok)
    okno.setObjectName("Shell")
    konteyner = QFrame()
    if hasattr(okno, "setCentralWidget"):
        okno.setCentralWidget(konteyner)
    else:
        razmetka = QVBoxLayout(okno)
        razmetka.setContentsMargins(0, 0, 0, 0)
        razmetka.addWidget(konteyner)
    konteyner.setObjectName("Shell")
    osnova = QVBoxLayout(konteyner)
    osnova.setContentsMargins(0, 0, 0, 0)
    osnova.setSpacing(0)
    shapka = Zagolovok()
    shapka.setObjectName("WindowBar")
    shapka.setFixedHeight(36)
    stroka = QHBoxLayout(shapka)
    stroka.setContentsMargins(12, 0, 3, 0)
    stroka.addWidget(nadpis(zagolovok))
    stroka.addStretch()
    zakryt = KnopkaZakrytiya()
    zakryt.setObjectName("Close")
    zakryt.setFixedWidth(36)
    zakryt.setAccessibleName("Закрыть")
    zakryt.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    if hasattr(zakryt, "setAutoDefault"):
        zakryt.setAutoDefault(False)
    zakryt.clicked.connect(okno.close)
    stroka.addWidget(zakryt)
    osnova.addWidget(shapka)
    return osnova


def shtrihovka():
    uzor = QPixmap(13, 13)
    uzor.fill(QColor("#1e293b"))
    kist = QPainter(uzor)
    kist.setRenderHint(QPainter.RenderHint.Antialiasing)
    kist.setPen(QPen(QColor("#475569"), 1.8))
    for sdvig in (-13, 0, 13):
        kist.drawLine(sdvig - 1, -1, sdvig + 14, 14)
    kist.end()
    return QBrush(uzor)


def shrift(razmer, zhirnyy=False):
    shrift_teksta = QFont("Segoe UI")
    shrift_teksta.setFamilies(["Segoe UI", "Segoe UI Symbol"])
    shrift_teksta.setPixelSize(razmer)
    shrift_teksta.setBold(zhirnyy)
    return shrift_teksta


class Plitka(QPushButton):
    """Плитка выбора бокса, карточка менеджера, строка программы или бонусов."""

    def __init__(self, vid):
        super().__init__()
        self.vid = vid
        self.setObjectName(vid)
        vysota = {"BoxChoice": 68, "BoxTile": 140, "Program": 46, "Bonus": 42}[vid]
        minimum = 32 if vid == "Program" else vysota
        stil = f"min-height:{minimum}px;max-height:{vysota}px;padding:0;border:none;"
        self.setStyleSheet("QPushButton {" + stil + "}")
        rost = QSizePolicy.Policy.Expanding if vid == "Program" else QSizePolicy.Policy.Fixed
        self.setSizePolicy(QSizePolicy.Policy.Ignored, rost)
        self.setCheckable(vid != "Bonus")
        self.setMouseTracking(True)

    def paintEvent(self, sobytie):
        kist = QPainter(self)
        kist.setRenderHint(QPainter.RenderHint.Antialiasing)
        u_menedzhera = self.vid == "BoxTile"
        vybran = self.isChecked()
        temnyy = vybran and self.isEnabled() and not u_menedzhera
        chasti = (self.text() + "\n\n\n").split("\n")
        shtrihovka_nuzhna = (self.vid == "BoxChoice" and not self.isEnabled()) or (
            u_menedzhera and chasti[1] == "обслуживание"
        )
        granica = 4 if u_menedzhera and vybran else 2
        fon = "#2563eb" if temnyy else "#1e3a8a" if u_menedzhera and vybran else "#1e293b"
        if self.underMouse() and self.isEnabled():
            fon = "#1d4ed8" if temnyy else "#334155"
        kist.setPen(QPen(QColor("#60a5fa" if vybran else "#64748b"), granica))
        kist.setBrush(shtrihovka() if shtrihovka_nuzhna else QBrush(QColor(fon)))
        otstup = granica // 2
        shirina, vysota = self.width(), self.height()
        kist.drawRoundedRect(otstup, otstup, shirina - granica, vysota - granica, 7, 7)
        if self.hasFocus() and self.style().styleHint(QStyle.StyleHint.SH_UnderlineShortcut):
            kist.setPen(QPen(QColor("#93c5fd"), 1, Qt.PenStyle.DotLine))
            kist.setBrush(Qt.BrushStyle.NoBrush)
            kist.drawRoundedRect(4, 4, shirina - 8, vysota - 8, 5, 5)
        kist.setPen(QColor("#fff" if temnyy else "#f1f5f9" if self.isEnabled() else "#94a3b8"))
        vyravnivanie = Qt.AlignmentFlag

        def napisat(znachenie, x, y, shirina, vysota, razmer, zhirnyy=False, poziciya=vyravnivanie.AlignLeft):
            kist.setFont(shrift(razmer, zhirnyy))
            while self.vid == "Program" and razmer > 12 and kist.fontMetrics().horizontalAdvance(znachenie) > shirina:
                razmer -= 1
                kist.setFont(shrift(razmer, zhirnyy))
            kist.drawText(
                QRect(x, y, shirina, vysota),
                vyravnivanie.AlignVCenter | poziciya,
                kist.fontMetrics().elidedText(znachenie, Qt.TextElideMode.ElideRight, shirina),
            )

        if self.vid == "BoxChoice":
            napisat(chasti[0], 0, 15, shirina, 20, 15, True, vyravnivanie.AlignHCenter)
            napisat(chasti[1], 0, 35, shirina, 19, 14, False, vyravnivanie.AlignHCenter)
        elif u_menedzhera:
            otstup_sboku = 16 if shirina >= 255 else 10
            napisat(chasti[0], otstup_sboku, 13, 87, 25, 17, True)
            kist.setFont(shrift(13, True))
            shirina_teksta = kist.fontMetrics().horizontalAdvance(chasti[1]) + 23
            kist.setBrush(QColor("#0f172a"))
            kist.setPen(QPen(QColor("#93c5fd"), 2))
            kist.drawRoundedRect(shirina - otstup_sboku - shirina_teksta, 15, shirina_teksta, 22, 11, 11)
            napisat(
                chasti[1],
                shirina - otstup_sboku - shirina_teksta,
                14,
                shirina_teksta,
                23,
                13,
                True,
                vyravnivanie.AlignHCenter,
            )
            for i, stroka in enumerate(chasti[2:4]):
                napisat(stroka, otstup_sboku, 43 + i * 22, shirina - otstup_sboku * 2, 22, 14)
        else:
            kist.setFont(shrift(15))
            shirina_teksta = kist.fontMetrics().horizontalAdvance(chasti[1]) + 2
            sleva = 16
            if temnyy:
                kist.setBrush(QColor("#ffffff"))
                centr = vysota // 2
                kist.drawPolygon(QPolygon([QPoint(14, centr - 7), QPoint(14, centr + 7), QPoint(25, centr)]))
                sleva = 30
            napisat(chasti[0], sleva, 0, shirina - sleva - shirina_teksta - 19, vysota, 15, True)
            napisat(
                chasti[1],
                shirina - 16 - shirina_teksta,
                0,
                shirina_teksta,
                vysota,
                15,
                False,
                vyravnivanie.AlignRight,
            )


class Setka(QTableWidget):
    def resizeEvent(self, sobytie):
        super().resizeEvent(sobytie)
        if hasattr(self, "doli"):
            shirina = self.viewport().width()
            for i, dolya in enumerate(self.doli[:-1]):
                self.setColumnWidth(i, round(shirina * dolya))


def tablica(zagolovki):
    tablica = Setka(0, len(zagolovki))
    tablica.setHorizontalHeaderLabels(zagolovki)
    tablica.verticalHeader().hide()
    tablica.verticalHeader().setDefaultSectionSize(34)
    tablica.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    tablica.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    tablica.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    tablica.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tablica.setWordWrap(False)
    shapka = tablica.horizontalHeader()
    shapka.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    shapka.setStretchLastSection(True)
    shapka.setFixedHeight(36)
    shapka.setHighlightSections(False)
    tablica.doli = {
        2: [0.68, 0.32],
        3: [0.40, 0.37, 0.23],
        4: [0.435, 0.11, 0.21, 0.245],
        7: [0.216, 0.12, 0.143, 0.132, 0.148, 0.132, 0.109],
    }[len(zagolovki)]
    for i in range(len(zagolovki)):
        sleva = i == 0 or zagolovki[i] == "Ед."
        tablica.horizontalHeaderItem(i).setTextAlignment(
            Qt.AlignmentFlag.AlignVCenter
            | (Qt.AlignmentFlag.AlignLeft if sleva else Qt.AlignmentFlag.AlignRight)
        )
    return tablica


def zapolnit(tablica, stroki, cveta=None):
    tablica.setRowCount(len(stroki))
    for nomer, ryad in enumerate(stroki):
        preduprezhdenie = bool(cveta and cveta[nomer])
        for stolbec, znachenie in enumerate(ryad):
            yacheyka = QTableWidgetItem(str(znachenie))
            if stolbec and tablica.horizontalHeaderItem(stolbec).text() != "Ед.":
                yacheyka.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if preduprezhdenie:
                yacheyka.setBackground(QColor("#572336"))
                yacheyka.setFont(shrift(14, True))
                if not stolbec:
                    yacheyka.setText("⚠ " + str(znachenie))
                    yacheyka.setForeground(QColor(KRASNYY))
            tablica.setItem(nomer, stolbec, yacheyka)


def ryad(*elementy, rastyanut=True, interval=12):
    panel = QWidget()
    razmetka = QHBoxLayout(panel)
    razmetka.setContentsMargins(0, 0, 0, 0)
    razmetka.setSpacing(interval)
    for element in elementy:
        razmetka.addWidget(element)
    if rastyanut:
        razmetka.addStretch()
    return panel


def prichina_blokirovki(metka, boksy):
    """Пояснение над кнопкой закрытия смены, пока в боксах есть клиенты."""
    metka.setVisible(bool(boksy))
    if not boksy:
        return
    if getattr(metka.window(), "kod_seansa", None):
        tekst = "Завершите мойку в этом окне (роль «Клиент»)"
    elif len(boksy) == 1:
        tekst = f"Завершите мойку в боксе № {boksy[0]}"
    elif len(boksy) <= 4:
        tekst = "Завершите мойки в боксах № " + ", ".join(map(str, boksy))
    else:
        tekst = f"Осталось завершить моек: {len(boksy)}"
    metka.setText(tekst)

def ubrat_plitku(ryad, plitka):
    ryad.removeWidget(plitka)
    plitka.hide()
    plitka.deleteLater()


def lenta_boksov(ryad, vysota):
    """Если карточки шире окна, до остальных боксов можно прокрутить ряд."""
    lenta = QScrollArea()
    lenta.setObjectName("Boxes")
    lenta.setFrameShape(QFrame.Shape.NoFrame)
    lenta.setWidgetResizable(True)
    lenta.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    lenta.setStyleSheet("""
        QScrollBar:horizontal {height:10px;background:#0f172a;}
        QScrollBar::handle:horizontal {background:#93c5fd;border-radius:4px;min-width:30px;}
        QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal {width:0;}
        QScrollBar::add-page:horizontal,QScrollBar::sub-page:horizontal {background:transparent;}
    """)
    lenta.setFixedHeight(vysota)
    lenta.horizontalScrollBar().rangeChanged.connect(
        lambda _, konec: lenta.setFixedHeight(vysota + (10 if konec else 0))
    )
    panel = QWidget()
    ryad.setContentsMargins(0, 0, 0, 0)
    ryad.setSizeConstraint(QHBoxLayout.SizeConstraint.SetMinAndMaxSize)
    panel.setLayout(ryad)
    lenta.setWidget(panel)
    return lenta


def sverit_boksy(boksy, ryad, gruppa, knopki, vid):
    """Обновить состав ряда после изменения таблицы boxes, сохранив выбор по id."""
    kody = [b["id"] for b in boksy]
    if kody == list(knopki):
        return
    for kod in knopki.keys() - set(kody):
        plitka = knopki.pop(kod)
        gruppa.removeButton(plitka)
        ubrat_plitku(ryad, plitka)
    for kod in kody:
        plitka = knopki.pop(kod, None)
        if plitka is None:
            plitka = Plitka(vid)
            plitka.setMinimumWidth(128 if vid == "BoxChoice" else 222)
            gruppa.addButton(plitka)
        else:
            ryad.removeWidget(plitka)
        ryad.addWidget(plitka)
        knopki[kod] = plitka
