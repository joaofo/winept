from winept.generator import (
    build_daily_payload,
    build_index_html,
    compute_category_stats,
    infer_region_terroir,
    normalize_text,
    parse_eur_price,
)


def test_normalize_text_decodes_entities_and_whitespace():
    assert normalize_text('  Jo&atilde;o&nbsp;Pires  ') == 'João Pires'


def test_parse_eur_price_supports_pt_and_en_formats():
    assert parse_eur_price('3,99 €') == 3.99
    assert parse_eur_price('1.234,56€') == 1234.56
    assert parse_eur_price('1,234.56') == 1234.56


def test_parse_eur_price_rejects_invalid_values():
    assert parse_eur_price('-2,00') is None
    assert parse_eur_price('abc') is None
    assert parse_eur_price(None) is None


def test_compute_category_stats_groups_and_sorts():
    rows = [
        {'category': 'Tinto', 'price_eur': 5.0},
        {'category': 'Branco', 'price_eur': 3.0},
        {'category': 'Tinto', 'price_eur': 7.0},
        {'category': 'Branco', 'price_eur': None},
    ]

    stats = compute_category_stats(rows)

    assert [x['category'] for x in stats] == ['Tinto', 'Branco']
    assert stats[0] == {
        'category': 'Tinto',
        'count_products': 2,
        'min_price_eur': 5.0,
        'max_price_eur': 7.0,
        'avg_price_eur': 6.0,
    }
    assert stats[1] == {
        'category': 'Branco',
        'count_products': 2,
        'min_price_eur': 3.0,
        'max_price_eur': 3.0,
        'avg_price_eur': 3.0,
    }


def test_infer_region_terroir_detects_common_patterns():
    assert infer_region_terroir('Reserva Douro Tinto') == 'Douro'
    assert infer_region_terroir('Vinho Verde Branco') == 'Vinho Verde'
    assert infer_region_terroir('Península de Setúbal Rosé') == 'Península de Setúbal'
    assert infer_region_terroir('Sem indicação de região') is None


def test_build_daily_payload_adds_regiao_field():
    payload = build_daily_payload(
        [
            {
                'retailer': 'continente',
                'product_name': 'Castelo de Borba Alentejo Vinho Branco',
                'brand': 'Castelo de Borba',
                'category': 'Vinho Branco',
                'price_eur': 4.99,
            },
            {
                'retailer': 'continente',
                'product_name': 'Table Wine',
                'brand': 'Unknown',
                'category': 'Vinho Tinto',
                'regiao': 'Tejo',
                'price_eur': 2.99,
            },
        ],
        snapshot_date='2026-03-07',
        generated_at='2026-03-07T09:00:00+00:00',
    )

    rows = payload['rows']
    assert rows[0]['regiao'] == 'Alentejo'
    assert rows[1]['regiao'] == 'Tejo'


def test_build_index_html_contains_age_gate_branding_and_attribution():
    html = build_index_html('João Fonseca')
    assert 'Are you over 21?' in html
    assert 'To visit this website, you must be of legal drinking and purchasing age' in html
    assert '#f7e26b' in html.lower()
    assert 'João Fonseca' in html
    assert 'product-search' in html
