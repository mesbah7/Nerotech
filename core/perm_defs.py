"""Single source of truth for the permission matrix (module x action)."""

MODULES = [
    ("items", "الأصناف"),
    ("customers", "العملاء"),
    ("suppliers", "الموردون"),
    ("sales", "المبيعات"),
    ("purchases", "المشتريات"),
    ("treasury", "الخزينة"),
    ("reports", "التقارير"),
    ("employees", "الموظفون والمرتبات"),
    ("users", "المستخدمون"),
    ("settings", "الإعدادات والنسخ الاحتياطي"),
]

ACTIONS = [
    ("view", "عرض"),
    ("add", "إضافة"),
    ("change", "تعديل"),
    ("delete", "حذف"),
    ("print", "طباعة"),
]

PERMISSIONS = tuple(
    (f"{m}_{a}", f"{ml} - {al}") for m, ml in MODULES for a, al in ACTIONS
)
