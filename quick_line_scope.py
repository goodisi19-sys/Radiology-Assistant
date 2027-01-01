"""Study-type tags for explicitly curated personal quick lines."""
import re
from template_library_tools import infer_modality
MR=re.compile(r'(?<!\w)(?:мрт|мр|mri)(?!\w)|магнитно[ -]резонанс',re.I)
CT=re.compile(r'(?<!\w)(?:кт|мскт|скт|ct)(?!\w)|компьютерн\w* томограф',re.I)
SCOPES=('МРТ','КТ','Не определён','Общая')
def header_scope(text):
    """Use header/methodology, never a comparison mentioned in findings."""
    lines=[line.strip() for line in text[:2000].splitlines() if line.strip()]
    if not lines:return None
    candidates=[]
    for i,line in enumerate(lines[:5]):
        if re.match(r'^описание\s*[:：]',line,re.I):break
        if i==0 or re.match(r'^(?:методика|на серии|исследование выполнено)\b',line,re.I):
            candidates.append(line)
    header=' '.join(candidates)
    if MR.search(header) and CT.search(header):return 'Не определён'
    return infer_modality(header) or None
