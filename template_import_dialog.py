"""Local preview and explicit selection for import and exact duplicate cleanup."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication,QDialog,QDialogButtonBox,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QTreeWidget,QTreeWidgetItem,QPlainTextEdit,QProgressDialog,QMessageBox)
from dataclasses import replace
from template_library_tools import scan,prepare,planned_key,ImportCancelled


def scan_with_progress(parent,paths):
    p=QProgressDialog('Чтение выбранных шаблонов…','Отмена',0,0,parent);p.setWindowModality(Qt.WindowModality.WindowModal);p.setMinimumDuration(0);p.show();QApplication.processEvents()
    def progress(n,source):
        p.setLabelText(f'Проверено документов: {n}');QApplication.processEvents();return not p.wasCanceled()
    try:return scan(paths,progress)
    finally:p.close()


class ImportPreviewDialog(QDialog):
    def __init__(self,parent,library,parsed):
        super().__init__(parent);self.library=library;self.parsed=parsed;self.rows=[];self.duplicates=0;self.choices={};self._updating=False
        self.setWindowTitle('Импорт шаблонов — предварительный просмотр');self.resize(950,620)
        layout=QVBoxLayout(self);layout.addWidget(QLabel('Выберите шаблоны для импорта. Файлы остаются на диске; текст и методика не изменяются. Используйте шаблоны без данных пациентов.'))
        row=QHBoxLayout();row.addWidget(QLabel('Вид исследования:'));self.modality=QComboBox();self.modality.addItems(['Автоматически','МРТ','КТ']);row.addWidget(self.modality)
        row.addWidget(QLabel('Область:'));self.category=QComboBox();self.category.addItems(['Автоматически','ГМ','ОМТ','Позвоночник','Суставы','Брюшная полость','Мягкие ткани','Сосуды','Грудная клетка','Другие исследования']);row.addWidget(self.category);row.addStretch();layout.addLayout(row)
        self.summary=QLabel();layout.addWidget(self.summary)
        self.tree=QTreeWidget();self.tree.setHeaderLabels(['Шаблон','Папка в базе','Вид','Статус']);self.tree.setRootIsDecorated(False);layout.addWidget(self.tree,3)
        self.preview=QPlainTextEdit();self.preview.setReadOnly(True);self.preview.setPlaceholderText('Выберите строку для просмотра полного текста или причины пропуска');layout.addWidget(self.preview,2)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Импортировать выбранные');self.buttons.accepted.connect(self.accept);self.buttons.rejected.connect(self.reject);layout.addWidget(self.buttons)
        self.tree.itemChanged.connect(self.selection_changed);self.tree.currentItemChanged.connect(self.show_preview);self.modality.currentIndexChanged.connect(self.populate);self.category.currentIndexChanged.connect(self.populate);self.populate()
    def eligible(self,row):
        return row.status=='new' or row.duplicate_kind=='batch'
    def populate(self,*_):
        mode='' if self.modality.currentIndex()==0 else self.modality.currentText();category='' if self.category.currentIndex()==0 else self.category.currentText()
        self.rows=prepare(self.library,self.parsed,mode,category)
        self._updating=True
        try:
            self.tree.clear();self.preview.clear()
            labels={'new':'Добавить','duplicate':'Полный дубль','error':'Не импортирован','excluded':'Исключённая папка'}
            # Keep explicit choices keyed by the original scan row, not by a
            # mutable inferred category. At most one copy per exact key.
            preferred={}
            for i,row in enumerate(self.rows):
                if not self.eligible(row) or not self.choices.get(i,row.status=='new'):continue
                key=planned_key(row)
                if key not in preferred or (self.choices.get(i) is True and self.choices.get(preferred[key]) is not True):preferred[key]=i
            for i,row in enumerate(self.rows):
                label='Копия в папке — можно выбрать' if row.duplicate_kind=='batch' else labels.get(row.status,row.status)
                item=QTreeWidgetItem(self.tree,[row.title,row.folder,row.modality or 'Не определён',label]);item.setData(0,Qt.ItemDataRole.UserRole,i);item.setToolTip(0,row.source);item.setToolTip(3,row.detail)
                if self.eligible(row):
                    item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(0,Qt.CheckState.Checked if preferred.get(planned_key(row))==i else Qt.CheckState.Unchecked)
                else:item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        finally:self._updating=False
        self.refresh_summary();self.tree.resizeColumnToContents(0);self.tree.resizeColumnToContents(2)
    def selection_changed(self,item,column):
        if self._updating or column!=0:return
        i=item.data(0,Qt.ItemDataRole.UserRole)
        if i is None or not self.eligible(self.rows[i]):return
        checked=item.checkState(0)==Qt.CheckState.Checked;self.choices[i]=checked
        if checked:
            self._updating=True
            try:
                key=planned_key(self.rows[i])
                for j,row in enumerate(self.rows):
                    if j==i or not self.eligible(row) or planned_key(row)!=key:continue
                    other=self.tree.topLevelItem(j)
                    if other.checkState(0)==Qt.CheckState.Checked:
                        self.choices[j]=False;other.setCheckState(0,Qt.CheckState.Unchecked)
            finally:self._updating=False
        self.refresh_summary()
    def refresh_summary(self):
        self.duplicates=sum(r.status=='duplicate' for r in self.rows);new=sum(r.status=='new' for r in self.rows);errors=sum(r.status=='error' for r in self.rows);excluded=sum(r.status=='excluded' for r in self.rows)
        selected=len(self.selected())
        self.summary.setText(f'Найдено: {len(self.rows)} • Выбрано: {selected} • Новые: {new} • Полные дубли: {self.duplicates} • Ошибки: {errors} • Исключено: {excluded}')
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(selected>0)
    def show_preview(self,current,*_):
        if current is None:return
        row=self.rows[current.data(0,Qt.ItemDataRole.UserRole)];self.preview.setPlainText(row.content if row.content else row.detail)
    def selected(self):
        return [replace(r,status='new',duplicate_kind='',detail='') for i,r in enumerate(self.rows) if self.eligible(r) and self.tree.topLevelItem(i).checkState(0)==Qt.CheckState.Checked]


class DuplicatePreviewDialog(QDialog):
    def __init__(self,parent,groups):
        super().__init__(parent);self.groups=groups;self.setWindowTitle('Полные дубликаты — предварительный просмотр');self.resize(950,620)
        layout=QVBoxLayout(self);layout.addWidget(QLabel(f'Групп: {len(groups)}; удалить можно {sum(len(g)-1 for g in groups)} записей. В каждой выбранной группе сохранится один шаблон. Различия в строках, методике, области или виде исследования сохраняются.'))
        self.tree=QTreeWidget();self.tree.setHeaderLabels(['Шаблон','Папка','Область','Действие']);layout.addWidget(self.tree,3)
        for i,g in enumerate(groups):
            top=QTreeWidgetItem(self.tree,[f'Группа {i+1} ({len(g)})','','','Удалить дубли']);top.setFlags(top.flags()|Qt.ItemFlag.ItemIsUserCheckable);top.setCheckState(0,Qt.CheckState.Checked)
            for j,r in enumerate(g):
                child=QTreeWidgetItem(top,[r[1],r[6],r[2],'Оставить' if j==0 else 'Дубликат']);child.setData(0,Qt.ItemDataRole.UserRole,(i,j))
            top.setExpanded(True)
        self.preview=QPlainTextEdit();self.preview.setReadOnly(True);layout.addWidget(self.preview,2);self.tree.currentItemChanged.connect(self.show_preview)
        box=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);box.button(QDialogButtonBox.StandardButton.Ok).setText('Удалить выбранные дубли');box.accepted.connect(self.accept);box.rejected.connect(self.reject);layout.addWidget(box)
        self.tree.resizeColumnToContents(0)
    def show_preview(self,current,*_):
        if current is None:return
        tag=current.data(0,Qt.ItemDataRole.UserRole)
        if tag is not None:self.preview.setPlainText(self.groups[tag[0]][tag[1]][5])
    def selected(self):return [g for i,g in enumerate(self.groups) if self.tree.topLevelItem(i).checkState(0)==Qt.CheckState.Checked]
