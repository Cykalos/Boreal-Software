"""Pages purement visuelles : leurs contrôles n'ont aucun raccord USB."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget,QLabel,QPushButton,QLineEdit,QFrame,QVBoxLayout,QHBoxLayout,QGridLayout,QScrollArea
from .widgets import Switch,Check,Slider,ColorWheel,icon,Collapsible
from .catalog import assignment_groups
from .paths import ASSETS

def text(window,fr,en):return en if window.language=="en" else fr
def separator():
    line=QFrame();line.setObjectName("separator");line.setFixedWidth(1);return line
def passive(window,widget):
    widget.setEnabled(False);window.preview_controls.append(widget);return widget
def label(value):
    item=QLabel(value);item.setWordWrap(True);return item

def key_grid(window,*,active=False,handler=None,buttons=None,sections=None):
    handler=handler or window.assign_usage
    buttons=window.choice_buttons if buttons is None else buttons
    sections=window.key_sections if sections is None else sections
    holder=QWidget();rows=QVBoxLayout(holder);rows.setContentsMargins(0,0,0,0);rows.setSpacing(14)
    for title,items in zip((window.t("basic"),window.t("extended")),assignment_groups()):
        panel=QWidget();grid=QGridLayout(panel);grid.setContentsMargins(0,0,0,0);grid.setSpacing(3)
        for i,(name,usage) in enumerate(items):
            button=QPushButton(name.replace("&","&&"));button.setObjectName("keychoice");button.setCheckable(True);button.setMinimumSize(33,36)
            button.setToolTip(f"{name} · 00 {usage:02X} 00 00")
            if active:
                button.clicked.connect(lambda checked=False,u=usage:handler(u));buttons.append((button,usage))
            else:passive(window,button)
            grid.addWidget(button,i//21,i%21)
        section=Collapsible(title,panel);rows.addWidget(section)
        if active:sections.append((section,"basic" if len(sections)==0 else "extended"))
    rows.addStretch(1)
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(holder);scroll.setMinimumWidth(300)
    return scroll

def make_preview(window,page):
    root=QWidget();row=QHBoxLayout(root);row.setContentsMargins(28,24,24,22);row.setSpacing(20)
    if page in ("combination","macro","advanced"):
        left=QVBoxLayout();left.setContentsMargins(28,15,28,10)
        noun={"combination":("une combinaison de touches","a key combination"),"macro":("une macro","a macro"),"advanced":("une fonction avancée","an advanced function")}[page]
        help_label=label(text(window,f"1. Sélectionnez une touche en haut du clavier.\n2. Choisissez {noun[0]} à droite.\n3. Cliquez sur Appliquer pour confirmer.",f"1. Select a key on the keyboard.\n2. Choose {noun[1]} on the right.\n3. Click Apply to confirm."));help_label.setMaximumWidth(245);help_label.setObjectName("help")
        left.addStretch();left.addWidget(help_label);left.addSpacing(22)
        pair=QHBoxLayout();current=QLabel(text(window,"Aucune","None"));current.setObjectName("currentAssignment");pair.addWidget(current);pair.addWidget(QLabel("⇄"));field=passive(window,QLineEdit());field.setObjectName("newAssignment");pair.addWidget(field);left.addLayout(pair)
        buttons=QHBoxLayout();buttons.addStretch();buttons.addWidget(passive(window,QPushButton(window.t("default"))));buttons.addWidget(passive(window,QPushButton(window.t("apply"))));left.addLayout(buttons);left.addStretch()
        row.addLayout(left,1);row.addWidget(separator())
        if page=="combination":row.addWidget(key_grid(window),3)
        else:
            area=QVBoxLayout();area.setContentsMargins(24,5,0,0);plus=passive(window,QPushButton("＋"));plus.setFixedSize(58,58);plus.setStyleSheet("font-size:32px;border:1px dashed #c8cbd0;background:transparent;");area.addWidget(plus,0,Qt.AlignmentFlag.AlignLeft);area.addStretch();row.addLayout(area,3)
    elif page=="lighting":
        row.setContentsMargins(20,18,20,18);row.setSpacing(14)
        modes=QVBoxLayout();modes.addWidget(label(text(window,"Mode Lumière :","Lighting mode:")))
        mode_widget=QWidget();grid=QGridLayout(mode_widget);grid.setContentsMargins(0,0,0,0);grid.setSpacing(7)
        names=["Néon","Mire","Vague","Radar","Course","Aurore","Étoiles","Statique","Ondulation","Respiration","Touche Unique","Feux d’Artifice","Ripple Automatique","Réponse de Vitesse","Personnalisé"]
        for i,name in enumerate(names):
            button=passive(window,QPushButton(name));button.setMinimumWidth(92);button.setFixedHeight(33)
            if i==2:button.setObjectName("black")
            grid.addWidget(button,i//3,i%3)
        mode_widget.setFixedHeight(193);modes.addWidget(mode_widget);modes.addStretch();row.addLayout(modes,4);row.addWidget(separator())
        controls=QVBoxLayout()
        for title,value in ((text(window,"Luminosité","Brightness"),.85),(text(window,"Vitesse","Speed"),.05)):
            controls.addWidget(label(title));slider=passive(window,Slider(value));slider.setFixedHeight(24);controls.addWidget(slider);controls.addSpacing(8)
        controls.addWidget(label("Direction"));arrows=QHBoxLayout();arrows.setSpacing(3);window.direction_buttons=[]
        for name in ("arrow-left","arrow-right","arrow-up","arrow-down","arrows-in","arrows-out"):
            button=passive(window,QPushButton());button.setFixedSize(25,27);button.setIcon(icon(name,"#a1a7ae",17));button.setAccessibleName(name);arrows.addWidget(button);window.direction_buttons.append(button)
        controls.addLayout(arrows);controls.addStretch();row.addLayout(controls,2);row.addWidget(separator())
        colors=QVBoxLayout();colors.addWidget(passive(window,Check(text(window,"Couleur complète","Full color"))));colors.addWidget(passive(window,ColorWheel()));colors.addStretch();row.addLayout(colors,2)
        right=QVBoxLayout();heads=QHBoxLayout();heads.setSpacing(12);window.lighting_swatches=[]
        for title,color,name in ((text(window,"Couleur du premier plan","Foreground color"),"#ff0000","foregroundSwatch"),(text(window,"Couleur d’arrière-plan","Background color"),"#00ff00","backgroundSwatch")):
            column=QVBoxLayout();caption=label(title);caption.setFixedSize(108,36);column.addWidget(caption)
            sample=QLabel();sample.setObjectName(name);sample.setFixedSize(66,20);sample.setStyleSheet(f"background:{color};border:2px solid #999;border-radius:4px;");column.addWidget(sample);heads.addLayout(column);window.lighting_swatches.append(sample)
        right.addLayout(heads);right.addSpacing(14);bottom=QHBoxLayout();bottom.setSpacing(12)
        palette_widget=QWidget();palette_widget.setFixedSize(112,112);palette=QGridLayout(palette_widget);palette.setContentsMargins(0,0,0,0);palette.setSpacing(5)
        for i,color in enumerate(("#f00","#ff8000","#ffb000","#ffff00","#baffaa","#53ff48","#00ffb0","#00ffff","#0094ff","#2520ff","#6b00ff","#ec00ff","#ff6bfc","#ffb5ff","#000000","#ffffff")):
            item=QPushButton();item.setFixedSize(21,21);item.setStyleSheet(f"background:{color};border:1px solid #999;border-radius:10px;");palette.addWidget(passive(window,item),i//4,i%4)
        bottom.addWidget(palette_widget);rgb_widget=QWidget();rgb_widget.setFixedSize(104,112);rgb=QGridLayout(rgb_widget);rgb.setContentsMargins(0,0,0,0);rgb.setSpacing(8);window.rgb_controls=[]
        for i,(channel,value) in enumerate((("R","255"),("G","0"),("B","0"))):
            rgb.addWidget(QLabel(channel),i,0);field=passive(window,QLineEdit(value));field.setFixedSize(64,25);field.setAccessibleName(channel);rgb.addWidget(field,i,1);window.rgb_controls.append(field)
        bottom.addWidget(rgb_widget);right.addLayout(bottom);right.addStretch();row.addLayout(right,3);window.lighting_page=root
    elif page in ("actuation","polling","calibration"):
        illustration=QLabel();illustration.setPixmap(QPixmap(str(ASSETS/"switch.svg")).scaled(155,200,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation));row.addWidget(illustration)
        travel=QVBoxLayout();test=QHBoxLayout();test.addWidget(label(text(window,"Test de course","Travel test")));test.addWidget(passive(window,Switch()));travel.addLayout(test)
        gauge=QHBoxLayout();scale=QVBoxLayout()
        for value in range(5):scale.addWidget(QLabel(f"{value}.0 mm ━"));scale.addStretch()
        gauge.addLayout(scale);gauge.addWidget(passive(window,Slider(.4,True)));travel.addLayout(gauge);row.addLayout(travel)
        details=QVBoxLayout();details.setContentsMargins(20,0,0,0)
        if page=="actuation":
            details.addWidget(label(text(window,"Sélectionnez une ou plusieurs touches ci-dessus, puis ajustez l’activation.","Select one or more keys above, then adjust actuation.")));details.addSpacing(16)
            details.addWidget(label(text(window,"Point d’activation de la touche","Key actuation point")));values=QHBoxLayout();values.addWidget(passive(window,Slider(.425)),1)
            for value in ("−","1.70 mm","+"):values.addWidget(passive(window,QPushButton(value)))
            details.addLayout(values);details.addWidget(passive(window,Check(text(window,"Déclencheur Rapide","Rapid Trigger"))));details.addWidget(label(text(window,"Ajustez dynamiquement la course de déclenchement et de réinitialisation en fonction de votre pression.","Dynamically adjust trigger and reset travel according to key pressure.")))
        elif page=="polling":
            details.addWidget(label(text(window,"Fréquence d’interrogation de l’appareil","Device polling rate")));rates=QHBoxLayout()
            for rate in ("1 KHz","2 KHz","4 KHz","8 KHz"):
                button=passive(window,QPushButton(rate));rates.addWidget(button)
                if rate=="8 KHz":button.setObjectName("black")
            rates.addStretch();details.addLayout(rates)
        else:
            details.addWidget(label(text(window,"Calibration de touche unique","Single-key calibration")))
            button=passive(window,QPushButton(text(window,"Commencer la calibration","Start calibration")));button.setObjectName("black");details.addWidget(button,0,Qt.AlignmentFlag.AlignLeft)
            details.addSpacing(12);details.addWidget(label(text(window,"Calibration définitivement désactivée : opération non restaurable.","Calibration permanently disabled: this operation cannot be restored.")))
            details.addSpacing(14);details.addWidget(label(text(window,"Étapes de calibration :\n\n1   Commencer la calibration\n\n2   Appuyer sur la touche jusqu’en fin de course\n\n3   Attendre la validation\n\n4   Terminer la calibration","Calibration steps:\n\n1   Start calibration\n\n2   Press the key fully\n\n3   Wait for validation\n\n4   Finish calibration")))
        details.addStretch();row.addLayout(details,5)
    elif page=="socd":
        listing=QVBoxLayout();listing.addWidget(QLabel("0/20"));listing.addStretch();buttons=QHBoxLayout()
        for word in (text(window,"＋ Créer","＋ Create"),text(window,"Supprimer","Delete")):buttons.addWidget(passive(window,QPushButton(word)))
        listing.addLayout(buttons);row.addLayout(listing,1);row.addWidget(separator());row.addWidget(label(text(window,"Créer une touche SOCD","Create a SOCD key")),2);row.addWidget(separator());row.addWidget(key_grid(window),5)
    elif page=="other":
        controls=QVBoxLayout();controls.addWidget(label(text(window,"Si le verrouillage de la touche Windows est activé :","If Windows key lock is enabled:")))
        for i,word in enumerate((text(window,"Désactiver la touche Windows","Disable Windows key"),"Shift+Tab","Alt+Tab","Alt+F4")):
            controls.addWidget(passive(window,Check(word,i==0)))
        controls.addStretch();row.addLayout(controls);row.addWidget(separator());row.addStretch(3)
    return root
