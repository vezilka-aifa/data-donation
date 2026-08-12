from django.db import migrations, models


DIALECT_CHOICES = [
    ("unknown", "Непознат"),
    ("tetovski", "Тетовски (Долнополошки)"),
    ("vratnicki", "Вратнички"),
    ("skopskocrnogorski", "Скопскоцрногорски"),
    ("kumanovski", "Кумановски"),
    ("kratovski", "Кратовски"),
    ("krivopalanecki", "Кривопаланечки"),
    ("ovcepolski", "Овчеполски"),
    ("prilepsko_bitolski", "Прилепско-битолски"),
    ("kicevsko_porecki", "Кичевско-поречки"),
    ("skopsko_veleski", "Скопско-велешки"),
    ("gostivarski", "Гостиварски (Горнополошки)"),
    ("goranski", "Горански"),
    ("rekanski", "Рекански"),
    ("galicki", "Галички"),
    ("debarski", "Дебарски"),
    ("drimkolsko_golobrdski", "Дримколско-голобрдски"),
    ("vevcansko_radoski", "Вевчанско-радошки"),
    ("struski", "Струшки"),
    ("ohridski", "Охридски"),
    ("gornoprespanski", "Горнопреспански"),
    ("dolnoprespanski", "Долнопреспански"),
    ("tikvesko_mariovski", "Тиквешко-мариовски"),
    ("stipsko_kocanski", "Штипско-кочански"),
    ("strumicki", "Струмички"),
    ("malesevsko_pirinski", "Малешевско-пирински"),
    ("nestramsko_kostenarski", "Нестрамско-костенарски"),
    ("goricki", "Горички (Корчански)"),
    ("kosturski", "Костурски"),
    ("solunsko_vodenski", "Солунско-воденски"),
    ("sersko_dramsko", "Серско-драмско-лагадинско-неврокопски"),
]


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0015_submission_self_text_fields"),
    ]

    operations = [
        migrations.AlterField(
            model_name="availabletext",
            name="dialect",
            field=models.CharField(
                blank=True,
                choices=DIALECT_CHOICES,
                db_comment=(
                    "Curated dialect of this source text; null for "
                    "legacy / unlabelled rows. Donor-asserted dialect "
                    "lives on the Submission model and can differ from "
                    "this curated value."
                ),
                db_index=True,
                max_length=24,
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name="audiosubmission",
            name="dialect",
            field=models.CharField(
                blank=True,
                choices=DIALECT_CHOICES,
                db_comment=(
                    "Donor-asserted dialect at submit time. Independent "
                    "from AvailableText.dialect; captures the donor's "
                    "actual spoken style which may differ from the "
                    "source text's regional dialect."
                ),
                db_index=True,
                max_length=24,
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name="handwrittensubmission",
            name="dialect",
            field=models.CharField(
                blank=True,
                choices=DIALECT_CHOICES,
                db_comment=(
                    "Donor-asserted dialect at submit time. Independent "
                    "from AvailableText.dialect; useful for capturing the "
                    "donor's actual reading/writing style which may differ "
                    "from the source text's regional dialect."
                ),
                db_index=True,
                max_length=24,
                null=True,
            ),
        ),
    ]
