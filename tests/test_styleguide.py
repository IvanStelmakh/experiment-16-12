import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_styleguide_hidden_from_anonymous_and_students(client, student_client, settings):
    # Staff only, even with DEBUG on (SPEC.md → "Design").
    settings.DEBUG = True
    assert client.get(reverse("styleguide:index")).status_code == 404
    assert student_client.get(reverse("styleguide:index")).status_code == 404
    assert student_client.get(reverse("styleguide:dialog")).status_code == 404


def test_styleguide_for_staff(admin_client_staff):
    response = admin_client_staff.get(reverse("styleguide:index"))
    assert response.status_code == 200
    html = response.content.decode()
    assert "Стайлгайд" in html
    assert "data-math" in html
    assert "callout--key" in html
    assert "Попытка 3 из 3" in html
    assert "Попытка 1 из 1" in html and "Твой выбор · неверно" in html
    assert "Решение понятно" in html
    assert "Разбор решения" in html
    assert "План проверки" in html and "verification-heading" in html
    assert "Прочитай материал, прежде чем приступить к задачам." in html
    assert "Перейти к упражнениям" in html
    assert "Заключение" in html and "4. Заключение" not in html
    assert "Прикрепить фото" not in html and 'type="file"' not in html
    assert all(f"Скопировать знак {symbol}" in html for symbol in "⊕⊙αβ")
    assert "Самостоятельно —" not in html
    assert html.count("data-number") == 14
    assert "Пункт 1 из 11" in html and "property-table" in html
    assert "numbers_choice" in html and "dist_counter" in html
    assert "step-conclusion" in html
    assert admin_client_staff.get(reverse("styleguide:dialog")).status_code == 200


def test_styleguide_link_in_header_for_staff_only(admin_client_staff, student_client):
    url = reverse("styleguide:index")
    assert url in admin_client_staff.get(reverse("home")).content.decode()
    assert url not in student_client.get(reverse("home")).content.decode()
