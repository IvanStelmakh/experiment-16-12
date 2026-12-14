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
    assert admin_client_staff.get(reverse("styleguide:dialog")).status_code == 200


def test_styleguide_link_in_header_for_staff_only(admin_client_staff, student_client):
    url = reverse("styleguide:index")
    assert url in admin_client_staff.get(reverse("home")).content.decode()
    assert url not in student_client.get(reverse("home")).content.decode()
