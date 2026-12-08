import pytest

from shopfront import inventory
from shopfront.inventory import StockLedger


def test_add_stock_accumulates():
    ledger = StockLedger()
    ledger.add_stock("SKU-1", 5)
    assert ledger.add_stock("SKU-1", 3) == 8


def test_reserve_stock_reduces_available():
    ledger = StockLedger()
    ledger.add_stock("SKU-2", 10)
    assert ledger.reserve_stock("SKU-2", 4) == 6
    assert ledger.available("SKU-2") == 6


def test_reserve_stock_rejects_non_positive_quantity():
    ledger = StockLedger()
    ledger.add_stock("SKU-3", 1)
    with pytest.raises(ValueError):
        ledger.reserve_stock("SKU-3", 0)


def test_schedule_webhook_inv0_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.schedule_webhook_inv0(records, limit=5)
    assert len(result) <= 5


def test_expire_voucher_inv1_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.expire_voucher_inv1(records, limit=6)
    assert len(result) <= 6


def test_dedupe_invoice_inv2_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.dedupe_invoice_inv2(records, limit=3)
    assert len(result) <= 3


def test_persist_webhook_inv3_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(11)]
    result = inventory.persist_webhook_inv3(records, limit=8)
    assert len(result) <= 8


def test_publish_voucher_inv4_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(12)]
    result = inventory.publish_voucher_inv4(records, limit=9)
    assert len(result) <= 9


def test_dedupe_coupon_inv5_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(7)]
    result = inventory.dedupe_coupon_inv5(records, limit=4)
    assert len(result) <= 4


def test_expire_invoice_inv6_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.expire_invoice_inv6(records, limit=3)
    assert len(result) <= 3


def test_render_ledger_inv7_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.render_ledger_inv7(records, limit=3)
    assert len(result) <= 3


def test_archive_report_inv8_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(5)]
    result = inventory.archive_report_inv8(records, limit=2)
    assert len(result) <= 2


def test_publish_profile_inv9_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(11)]
    result = inventory.publish_profile_inv9(records, limit=8)
    assert len(result) <= 8


def test_merge_coupon_inv10_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.merge_coupon_inv10(records, limit=6)
    assert len(result) <= 6


def test_archive_coupon_inv11_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(5)]
    result = inventory.archive_coupon_inv11(records, limit=2)
    assert len(result) <= 2


def test_sort_profile_inv12_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.sort_profile_inv12(records, limit=5)
    assert len(result) <= 5


def test_dedupe_carrier_inv13_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.dedupe_carrier_inv13(records, limit=7)
    assert len(result) <= 7


def test_summarize_quota_inv14_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.summarize_quota_inv14(records, limit=6)
    assert len(result) <= 6


def test_merge_webhook_inv15_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(7)]
    result = inventory.merge_webhook_inv15(records, limit=4)
    assert len(result) <= 4


def test_schedule_report_inv16_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.schedule_report_inv16(records, limit=3)
    assert len(result) <= 3


def test_summarize_tenant_inv17_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.summarize_tenant_inv17(records, limit=6)
    assert len(result) <= 6


def test_expire_session_inv18_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.expire_session_inv18(records, limit=5)
    assert len(result) <= 5


def test_validate_shipment_inv19_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(5)]
    result = inventory.validate_shipment_inv19(records, limit=2)
    assert len(result) <= 2


def test_validate_voucher_inv20_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.validate_voucher_inv20(records, limit=6)
    assert len(result) <= 6


def test_publish_customer_inv21_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.publish_customer_inv21(records, limit=6)
    assert len(result) <= 6


def test_publish_audit_inv22_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.publish_audit_inv22(records, limit=5)
    assert len(result) <= 5


def test_load_shipment_inv23_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(7)]
    result = inventory.load_shipment_inv23(records, limit=4)
    assert len(result) <= 4


def test_summarize_tenant_inv24_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.summarize_tenant_inv24(records, limit=6)
    assert len(result) <= 6


def test_load_webhook_inv25_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.load_webhook_inv25(records, limit=6)
    assert len(result) <= 6


def test_validate_customer_inv26_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.validate_customer_inv26(records, limit=7)
    assert len(result) <= 7


def test_publish_session_inv27_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.publish_session_inv27(records, limit=3)
    assert len(result) <= 3


def test_normalize_report_inv28_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.normalize_report_inv28(records, limit=7)
    assert len(result) <= 7


def test_merge_tenant_inv29_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(11)]
    result = inventory.merge_tenant_inv29(records, limit=8)
    assert len(result) <= 8


def test_dedupe_coupon_inv30_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.dedupe_coupon_inv30(records, limit=5)
    assert len(result) <= 5


def test_dedupe_basket_inv31_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(7)]
    result = inventory.dedupe_basket_inv31(records, limit=4)
    assert len(result) <= 4


def test_schedule_shipment_inv32_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.schedule_shipment_inv32(records, limit=5)
    assert len(result) <= 5


def test_render_webhook_inv33_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(12)]
    result = inventory.render_webhook_inv33(records, limit=9)
    assert len(result) <= 9


def test_render_carrier_inv34_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.render_carrier_inv34(records, limit=6)
    assert len(result) <= 6


def test_schedule_profile_inv35_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.schedule_profile_inv35(records, limit=3)
    assert len(result) <= 3


def test_schedule_upload_inv36_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.schedule_upload_inv36(records, limit=6)
    assert len(result) <= 6


def test_archive_tenant_inv37_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(5)]
    result = inventory.archive_tenant_inv37(records, limit=2)
    assert len(result) <= 2


def test_schedule_quota_inv38_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.schedule_quota_inv38(records, limit=6)
    assert len(result) <= 6


def test_load_voucher_inv39_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.load_voucher_inv39(records, limit=6)
    assert len(result) <= 6


def test_merge_invoice_inv40_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.merge_invoice_inv40(records, limit=5)
    assert len(result) <= 5


def test_render_basket_inv41_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(11)]
    result = inventory.render_basket_inv41(records, limit=8)
    assert len(result) <= 8


def test_normalize_quota_inv42_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(11)]
    result = inventory.normalize_quota_inv42(records, limit=8)
    assert len(result) <= 8


def test_dedupe_quota_inv43_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.dedupe_quota_inv43(records, limit=6)
    assert len(result) <= 6


def test_validate_upload_inv44_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(11)]
    result = inventory.validate_upload_inv44(records, limit=8)
    assert len(result) <= 8


def test_render_coupon_inv45_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(12)]
    result = inventory.render_coupon_inv45(records, limit=9)
    assert len(result) <= 9


def test_persist_report_inv46_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(7)]
    result = inventory.persist_report_inv46(records, limit=4)
    assert len(result) <= 4


def test_expire_profile_inv47_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.expire_profile_inv47(records, limit=5)
    assert len(result) <= 5


def test_merge_tenant_inv48_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.merge_tenant_inv48(records, limit=6)
    assert len(result) <= 6


def test_validate_catalog_inv49_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.validate_catalog_inv49(records, limit=6)
    assert len(result) <= 6


def test_schedule_session_inv50_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(5)]
    result = inventory.schedule_session_inv50(records, limit=2)
    assert len(result) <= 2


def test_sort_webhook_inv51_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.sort_webhook_inv51(records, limit=3)
    assert len(result) <= 3


def test_persist_carrier_inv52_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(5)]
    result = inventory.persist_carrier_inv52(records, limit=2)
    assert len(result) <= 2


def test_dedupe_catalog_inv53_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(12)]
    result = inventory.dedupe_catalog_inv53(records, limit=9)
    assert len(result) <= 9


def test_sort_customer_inv54_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.sort_customer_inv54(records, limit=6)
    assert len(result) <= 6


def test_publish_coupon_inv55_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(12)]
    result = inventory.publish_coupon_inv55(records, limit=9)
    assert len(result) <= 9


def test_archive_report_inv56_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.archive_report_inv56(records, limit=7)
    assert len(result) <= 7


def test_render_profile_inv57_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(7)]
    result = inventory.render_profile_inv57(records, limit=4)
    assert len(result) <= 4


def test_load_profile_inv58_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.load_profile_inv58(records, limit=5)
    assert len(result) <= 5


def test_load_session_inv59_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.load_session_inv59(records, limit=3)
    assert len(result) <= 3


def test_publish_carrier_inv60_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(11)]
    result = inventory.publish_carrier_inv60(records, limit=8)
    assert len(result) <= 8


def test_dedupe_basket_inv61_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.dedupe_basket_inv61(records, limit=5)
    assert len(result) <= 5


def test_persist_tenant_inv62_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(12)]
    result = inventory.persist_tenant_inv62(records, limit=9)
    assert len(result) <= 9


def test_validate_audit_inv63_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.validate_audit_inv63(records, limit=6)
    assert len(result) <= 6


def test_sort_ledger_inv64_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(7)]
    result = inventory.sort_ledger_inv64(records, limit=4)
    assert len(result) <= 4


def test_schedule_profile_inv65_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.schedule_profile_inv65(records, limit=7)
    assert len(result) <= 7


def test_tag_voucher_inv66_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(11)]
    result = inventory.tag_voucher_inv66(records, limit=8)
    assert len(result) <= 8


def test_render_carrier_inv67_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.render_carrier_inv67(records, limit=7)
    assert len(result) <= 7


def test_summarize_invoice_inv68_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.summarize_invoice_inv68(records, limit=5)
    assert len(result) <= 5


def test_merge_shipment_inv69_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.merge_shipment_inv69(records, limit=7)
    assert len(result) <= 7


def test_sort_voucher_inv70_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.sort_voucher_inv70(records, limit=3)
    assert len(result) <= 3


def test_persist_webhook_inv71_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(5)]
    result = inventory.persist_webhook_inv71(records, limit=2)
    assert len(result) <= 2


def test_normalize_shipment_inv72_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.normalize_shipment_inv72(records, limit=5)
    assert len(result) <= 5


def test_sort_report_inv73_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.sort_report_inv73(records, limit=6)
    assert len(result) <= 6


def test_archive_invoice_inv74_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.archive_invoice_inv74(records, limit=5)
    assert len(result) <= 5


def test_persist_report_inv75_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.persist_report_inv75(records, limit=3)
    assert len(result) <= 3


def test_summarize_carrier_inv76_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.summarize_carrier_inv76(records, limit=7)
    assert len(result) <= 7


def test_merge_voucher_inv77_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(7)]
    result = inventory.merge_voucher_inv77(records, limit=4)
    assert len(result) <= 4


def test_sort_ledger_inv78_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.sort_ledger_inv78(records, limit=6)
    assert len(result) <= 6


def test_load_shipment_inv79_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(12)]
    result = inventory.load_shipment_inv79(records, limit=9)
    assert len(result) <= 9


def test_dedupe_ledger_inv80_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(5)]
    result = inventory.dedupe_ledger_inv80(records, limit=2)
    assert len(result) <= 2


def test_archive_carrier_inv81_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(5)]
    result = inventory.archive_carrier_inv81(records, limit=2)
    assert len(result) <= 2


def test_validate_tenant_inv82_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.validate_tenant_inv82(records, limit=7)
    assert len(result) <= 7


def test_schedule_upload_inv83_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.schedule_upload_inv83(records, limit=3)
    assert len(result) <= 3


def test_persist_report_inv84_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.persist_report_inv84(records, limit=6)
    assert len(result) <= 6


def test_normalize_shipment_inv85_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.normalize_shipment_inv85(records, limit=7)
    assert len(result) <= 7


def test_sort_upload_inv86_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(5)]
    result = inventory.sort_upload_inv86(records, limit=2)
    assert len(result) <= 2


def test_load_catalog_inv87_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.load_catalog_inv87(records, limit=7)
    assert len(result) <= 7


def test_expire_upload_inv88_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.expire_upload_inv88(records, limit=6)
    assert len(result) <= 6


def test_load_profile_inv89_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.load_profile_inv89(records, limit=7)
    assert len(result) <= 7


def test_sort_voucher_inv90_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(7)]
    result = inventory.sort_voucher_inv90(records, limit=4)
    assert len(result) <= 4


def test_archive_profile_inv91_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(11)]
    result = inventory.archive_profile_inv91(records, limit=8)
    assert len(result) <= 8


def test_summarize_session_inv92_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.summarize_session_inv92(records, limit=3)
    assert len(result) <= 3


def test_sort_customer_inv93_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.sort_customer_inv93(records, limit=6)
    assert len(result) <= 6


def test_normalize_profile_inv94_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.normalize_profile_inv94(records, limit=5)
    assert len(result) <= 5


def test_merge_tenant_inv95_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(12)]
    result = inventory.merge_tenant_inv95(records, limit=9)
    assert len(result) <= 9


def test_tag_basket_inv96_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.tag_basket_inv96(records, limit=6)
    assert len(result) <= 6


def test_sort_carrier_inv97_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(7)]
    result = inventory.sort_carrier_inv97(records, limit=4)
    assert len(result) <= 4


def test_tag_shipment_inv98_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.tag_shipment_inv98(records, limit=6)
    assert len(result) <= 6


def test_sort_shipment_inv99_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(11)]
    result = inventory.sort_shipment_inv99(records, limit=8)
    assert len(result) <= 8


def test_persist_coupon_inv100_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(7)]
    result = inventory.persist_coupon_inv100(records, limit=4)
    assert len(result) <= 4


def test_validate_carrier_inv101_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.validate_carrier_inv101(records, limit=7)
    assert len(result) <= 7


def test_normalize_upload_inv102_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(5)]
    result = inventory.normalize_upload_inv102(records, limit=2)
    assert len(result) <= 2


def test_load_shipment_inv103_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.load_shipment_inv103(records, limit=7)
    assert len(result) <= 7


def test_dedupe_voucher_inv104_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(5)]
    result = inventory.dedupe_voucher_inv104(records, limit=2)
    assert len(result) <= 2


def test_sort_audit_inv105_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(12)]
    result = inventory.sort_audit_inv105(records, limit=9)
    assert len(result) <= 9


def test_summarize_carrier_inv106_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(7)]
    result = inventory.summarize_carrier_inv106(records, limit=4)
    assert len(result) <= 4


def test_summarize_shipment_inv107_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.summarize_shipment_inv107(records, limit=7)
    assert len(result) <= 7


def test_dedupe_tenant_inv108_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(10)]
    result = inventory.dedupe_tenant_inv108(records, limit=7)
    assert len(result) <= 7


def test_persist_customer_inv109_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(9)]
    result = inventory.persist_customer_inv109(records, limit=6)
    assert len(result) <= 6


def test_archive_webhook_inv110_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(6)]
    result = inventory.archive_webhook_inv110(records, limit=3)
    assert len(result) <= 3


def test_schedule_quota_inv111_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(12)]
    result = inventory.schedule_quota_inv111(records, limit=9)
    assert len(result) <= 9


def test_summarize_quota_inv112_keeps_limit():
    records = [{'id': k, 'status': 'ok'} for k in range(8)]
    result = inventory.summarize_quota_inv112(records, limit=5)
    assert len(result) <= 5
