import unittest

from document_context_rank import document_context_score


def score(document, phrase):
    return document_context_score(document, len(document), {"phrase": phrase})


class DocumentContextRankTests(unittest.TestCase):
    def test_same_anatomy_boosts(self):
        self.assertGreater(
            score(
                "Описание:\nНа уровне L4-L5 определяется протрузия диска.\nНа уровне ",
                "На уровне L4-L5 протрузия межпозвонкового диска.",
            ),
            0,
        )

    def test_no_previous_line(self):
        self.assertEqual(score("На уровне L4-L5 ", "На уровне L4-L5 протрузия диска."), 0)

    def test_opposite_side_abstains(self):
        self.assertEqual(
            score(
                "В правом коленном суставе определяется отек мениска.\nВ правом ",
                "В левом коленном суставе определяется отек мениска.",
            ),
            0,
        )

    def test_conflicting_level_abstains(self):
        self.assertEqual(
            score(
                "На уровне L4-L5 определяется протрузия диска.\nНа уровне L4-L5 ",
                "На уровне L5-S1 определяется протрузия диска.",
            ),
            0,
        )

    def test_negation_not_reinforced(self):
        self.assertEqual(
            score(
                "Очаговые изменения не выявляются в печени.\nПечень ",
                "В печени выявляются очаговые изменения.",
            ),
            0,
        )

    def test_current_line_not_used_as_evidence(self):
        self.assertEqual(
            score(
                "Описание:\nНа уровне L4-L5 протрузия диска",
                "На уровне L4-L5 протрузия диска.",
            ),
            0,
        )

    def test_does_not_invent_numbers(self):
        self.assertEqual(
            score(
                "На уровне L4-L5 определяется протрузия 4 мм.\nНа уровне ",
                "На уровне L5-S1 определяется протрузия 8 мм.",
            ),
            0,
        )

    def test_bounded(self):
        self.assertLessEqual(
            score(
                ("На уровне L4-L5 определяется протрузия диска.\n" * 100) + "На уровне ",
                "На уровне L4-L5 определяется протрузия диска.",
            ),
            1.25,
        )


if __name__ == "__main__":
    unittest.main()
