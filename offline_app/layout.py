"""Construction de l'interface 0.7 ; aucune connexion HID dans les pages."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap,QPainter,QPen,QColor,QFont
from PySide6.QtWidgets import QWidget,QFrame,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,QGridLayout,QStackedWidget,QLineEdit,QProgressBar,QMenu
from .widgets import Dropdown,SiteTabs,Switch,icon,shadow,PageStack
from .previews import make_preview,key_grid,separator,text
from .keyboard import KeyboardView
from .paths import ASSETS,APP_ROOT

class WelcomeSteps(QWidget):
    def __init__(self):super().__init__();self.stage=0;self.language="fr";self.setMinimumSize(460,100)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        middle=self.width()/2;positions=(middle-160,middle,middle+160)
        p.setPen(QPen(QColor("#dddddd"),1));p.drawLine(round(positions[0]),27,round(positions[-1]),27)
        for i,x in enumerate(positions):
            p.setPen(QPen(QColor("#ededed"),5));p.setBrush(QColor("#111111" if i<=self.stage else "#cccccc"));p.drawEllipse(round(x-14),13,28,28)
            p.setPen(QColor("#ffffff"));p.drawText(round(x-5),32,"✓" if i<self.stage else str(i+1))
            p.setPen(QColor("#606060"));label=("Connecter","Lire la configuration","Prêt")[i] if self.language=="fr" else ("Connect","Read configuration","Ready")[i]
            p.drawText(round(x-95),57,190,34,Qt.AlignmentFlag.AlignCenter,label)

def build_layout(window):
    w=window;w.preview_controls=[];w.active_page="assign";w.modal_overlay=None
    w.screens=QStackedWidget();welcome=QWidget();welcome.setObjectName("welcome");start=QVBoxLayout(welcome);start.setContentsMargins(50,50,50,50)
    start.addStretch(3);w.welcome_steps=WelcomeSteps();start.addWidget(w.welcome_steps,0,Qt.AlignmentFlag.AlignHCenter);start.addSpacing(40)
    w.welcome_title=QLabel();w.welcome_title.setAlignment(Qt.AlignmentFlag.AlignCenter);w.welcome_title.setStyleSheet("font-size:22px;font-weight:700;");start.addWidget(w.welcome_title)
    start.addSpacing(22);w.connect_button=w.button("connect",w.connect_device);w.connect_button.setObjectName("primary");w.connect_button.setFixedSize(250,44);start.addWidget(w.connect_button,0,Qt.AlignmentFlag.AlignHCenter)
    w.welcome_status=QLabel();w.welcome_status.setAlignment(Qt.AlignmentFlag.AlignCenter);w.welcome_status.setObjectName("muted");start.addWidget(w.welcome_status)
    w.restore_button=w.button("restore",w.restore_dialog);w.restore_button.setFixedWidth(250);start.addWidget(w.restore_button,0,Qt.AlignmentFlag.AlignHCenter)
    start.addStretch(4);mention=QLabel("Configurateur hors ligne non officiel, compatible Tryhard 65 % (SXZ66KEYHEARGB)");mention.setAlignment(Qt.AlignmentFlag.AlignCenter);mention.setObjectName("muted");start.addWidget(mention)
    w.screens.addWidget(welcome)
    workspace=QWidget();workspace.setObjectName("workspace");outer=QHBoxLayout(workspace);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
    w.sidebar=QFrame();w.sidebar.setObjectName("sidebar");w.sidebar.setFixedWidth(176);side=QVBoxLayout(w.sidebar);side.setContentsMargins(0,0,0,12);side.setSpacing(0)
    logo=QLabel();logo.setAlignment(Qt.AlignmentFlag.AlignCenter);logo.setFixedHeight(72)
    personal=next((APP_ROOT/"assets-local"/name for name in ("logo.png","logo.svg","logo.webp") if (APP_ROOT/"assets-local"/name).is_file()),None)
    logo.setPixmap(QPixmap(str(personal or ASSETS/"boreal-logo.svg")).scaled(145,55,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation));side.addWidget(logo)
    line=separator();line.setFixedHeight(1);line.setMaximumWidth(10000);line.setFixedWidth(176);side.addWidget(line)
    heading=QHBoxLayout();heading.setContentsMargins(12,18,6,12);heading.setSpacing(7);folder=QLabel();folder.setFixedSize(18,18);folder.setPixmap(icon("folder").pixmap(18,18));heading.addWidget(folder)
    title=w.label("profiles");title.setStyleSheet("font-weight:700;");heading.addWidget(title,1)
    more=QPushButton("⋯");more.setObjectName("pencil");more.setFixedSize(22,22);more.clicked.connect(lambda:w.profile_menu(w.active_profile));heading.addWidget(more);side.addLayout(heading)
    w.profile_buttons=[]
    for i in range(5):
        row=QHBoxLayout();row.setContentsMargins(0,0,0,0);row.setSpacing(0)
        button=QPushButton();button.setObjectName("profile");button.setCheckable(True);button.clicked.connect(lambda checked=False,index=i:w.select_profile(index))
        button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);button.customContextMenuRequested.connect(lambda pos,index=i:w.profile_menu(index));w.profile_buttons.append(button);row.addWidget(button,1)
        pencil=QPushButton();pencil.setObjectName("pencil");pencil.setFixedSize(25,31);pencil.setIcon(icon("pencil","#888888",13));pencil.clicked.connect(lambda checked=False,index=i:w.rename_profile(index));row.addWidget(pencil);side.addLayout(row)
    side.addStretch(2);line=separator();line.setFixedHeight(1);line.setFixedWidth(176);side.addWidget(line)
    w.menu_buttons={}
    for key,picture,page in (("mapping","cube","assign"),("lighting","bulb","lighting"),("actuation","grid","actuation"),("socd","hand","socd"),("other","puzzle","other")):
        button=w.button(key);button.setObjectName("menu");button.setIcon(icon(picture));button.setCheckable(True);button.clicked.connect(lambda checked=False,p=page:w.show_page(p));side.addWidget(button);w.menu_buttons[key]=button
    side.addStretch(3)
    footer=QHBoxLayout();footer.setContentsMargins(4,8,8,0);footer.setSpacing(3);footer.addWidget(w.label("language"))
    w.language_box=Dropdown();w.language_box.addItems(["Français","English"]);w.language_box.setCurrentIndex(w.language=="en");w.language_box.currentIndexChanged.connect(w.change_language);footer.addWidget(w.language_box)
    w.about_button=QPushButton();w.about_button.setObjectName("round");w.about_button.setIcon(icon("settings","#999999",20));w.about_button.setFixedSize(30,30);w.about_button.clicked.connect(w.about);footer.addWidget(w.about_button);side.addLayout(footer)
    w.theme_box=Dropdown(w);w.theme_box.addItems(["Clair","Sombre","Sakura"]);w.theme_box.setCurrentIndex(("light","dark","sakura").index(w.mode));w.theme_box.currentIndexChanged.connect(w.change_theme);w.theme_box.hide()
    w.offline_label=QLabel(w);w.offline_label.hide()
    outer.addWidget(w.sidebar)
    content=QWidget();content.setObjectName("content");main=QVBoxLayout(content);main.setContentsMargins(16,16,16,12);main.setSpacing(0);w.main_layout=main
    header=QHBoxLayout();w.connection_status=QLabel();w.connection_status.setObjectName("connectionStatus");header.addWidget(w.connection_status);header.addStretch()
    title=w.label("title");title.setObjectName("title");header.addWidget(title);header.addStretch();spacer=QWidget();spacer.setFixedWidth(90);header.addWidget(spacer);main.addLayout(header)
    w.status=QLabel();w.status.setObjectName("muted");w.status.setWordWrap(True);w.status.setMaximumHeight(28);main.addWidget(w.status)
    w.disconnect_banner=QLabel();w.disconnect_banner.setObjectName('disconnectBanner');w.disconnect_banner.hide();main.addWidget(w.disconnect_banner)
    w.fn_warning_label=QLabel();w.fn_warning_label.setObjectName("muted");w.fn_warning_label.setWordWrap(True);w.fn_warning_label.hide();main.addWidget(w.fn_warning_label)
    w.keyboard_stage=QFrame();w.keyboard_stage.setObjectName('keyboardStage');stage=QHBoxLayout(w.keyboard_stage);stage.setContentsMargins(0,18,0,8);stage.setSpacing(0);stage.addStretch();w.board_layout=stage
    layers=QVBoxLayout();layers.setContentsMargins(0,12,0,0);layers.setSpacing(8);w.layer_buttons=[]
    for name,key in (("default","default_layer"),("fn","fn_layer")):
        button=w.button(key);button.setObjectName("layer");button.setCheckable(True);button.setFixedSize(104,34);button.clicked.connect(lambda checked=False,n=name:w.select_layer(n));w.layer_buttons.append(button);layers.addWidget(button)
    layers.addStretch();stage.addLayout(layers)
    w.keyboard=KeyboardView();w.keyboard.selected.connect(w.select_key);shadow(w.keyboard,18,5,45);stage.addWidget(w.keyboard);stage.addStretch();main.addWidget(w.keyboard_stage,5)
    reload_row=QHBoxLayout();reload_row.addStretch();w.refresh_button=QPushButton();w.refresh_button.setObjectName("round");w.refresh_button.setFixedSize(32,32);w.refresh_button.setIcon(icon("refresh","#606060",18));w.refresh_button.clicked.connect(w.connect_device);reload_row.addWidget(w.refresh_button);reload_row.addStretch();main.addLayout(reload_row)
    w.pending=QLabel();w.pending.setObjectName("muted");w.pending.setAlignment(Qt.AlignmentFlag.AlignCenter);w.pending.setFixedHeight(18);main.addWidget(w.pending)
    editor=QFrame();editor.setObjectName("editor");edit=QVBoxLayout(editor);edit.setContentsMargins(0,0,0,0);edit.setSpacing(0);w.editor_frame=editor
    w.tabs=SiteTabs()
    for name,picture in (("assign","keyboard"),("combination","combination"),("macro","macro"),("advanced","advanced")):
        i=w.tabs.addTab(w.t(name));w.tabs.setTabIcon(i,picture)
    w.tabs.currentChanged.connect(w.tab_changed);edit.addWidget(w.tabs)
    w.feature_headers={};w.feature_header_stack=QStackedWidget();w.feature_header_stack.setFixedHeight(38);edit.addWidget(w.feature_header_stack);w.feature_header_stack.hide()
    w.soon_label=QLabel();w.soon_label.setObjectName("soon");edit.addWidget(w.soon_label)
    w.page_stack=PageStack();edit.addWidget(w.page_stack,1);w.page_indexes={};w.choice_buttons=[];w.key_sections=[]
    assign=QWidget();body=QHBoxLayout(assign);body.setContentsMargins(22,20,18,18);body.setSpacing(20);w.editor_body=body
    left=QVBoxLayout();left.setContentsMargins(30,0,28,0);left.addStretch(1)
    w.instructions=w.label("instructions");w.instructions.setObjectName("help");w.instructions.setWordWrap(True);w.instructions.setFixedWidth(245);left.addWidget(w.instructions);left.addSpacing(22)
    w.selected_label=w.label("none");w.selected_label.setObjectName("selection");w.selected_label.hide();left.addWidget(w.selected_label)
    pair=QHBoxLayout();pair.setSpacing(5);w.current_assignment=QLabel();w.current_assignment.setObjectName("currentAssignment");w.current_assignment.setMaximumWidth(100);pair.addWidget(w.current_assignment)
    pair.addWidget(QLabel("⇄"));w.new_assignment=QLineEdit();w.new_assignment.setReadOnly(True);w.new_assignment.setObjectName("newAssignment");pair.addWidget(w.new_assignment,1);left.addLayout(pair)
    w.mapping_label=QLabel();w.mapping_label.setWordWrap(True);w.mapping_label.setMaximumWidth(245);w.mapping_label.setObjectName("muted");left.addWidget(w.mapping_label)
    w.lock_label=QLabel();w.lock_label.setWordWrap(True);w.lock_label.setMaximumWidth(245);w.lock_label.setObjectName("muted");left.addWidget(w.lock_label)
    buttons=QHBoxLayout();buttons.addStretch();w.default_button=w.button("default",w.set_default);w.default_button.setObjectName("small");w.apply_button=w.button("apply",w.apply_dialog);w.apply_button.setObjectName("small");buttons.addWidget(w.default_button);buttons.addWidget(w.apply_button);left.addLayout(buttons);left.addStretch(1);body.addLayout(left,1);body.addWidget(separator());body.addWidget(key_grid(w,active=True),3)
    w.page_indexes["assign"]=w.page_stack.addWidget(assign)
    from .combination_editor import CombinationEditor
    w.combo_editor=CombinationEditor(w);w.page_indexes['combination']=w.page_stack.addWidget(w.combo_editor)
    for page in ("macro","advanced","lighting","actuation","polling","calibration","socd","other"):
        w.page_indexes[page]=w.page_stack.addWidget(make_preview(w,page))
    main.addWidget(editor,6);w.progress_caption=QLabel();w.progress_caption.hide();main.addWidget(w.progress_caption);w.progress=QProgressBar();w.progress.setRange(0,110);w.progress.setTextVisible(False);w.progress.hide();main.addWidget(w.progress)
    outer.addWidget(content,1);w.screens.addWidget(workspace);w.wrap_surface(w.screens);w.screens.setCurrentIndex(1 if w.demo else 0)
