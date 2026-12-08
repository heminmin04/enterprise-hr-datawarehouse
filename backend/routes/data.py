# -*- coding: utf-8 -*-
"""数据管理接口：上传导入、导入记录（仅校级管理员）"""
from flask import Blueprint, request, session

from backend.services import data_service
from backend.utils.auth import role_required
from backend.utils.response import ok, fail

data_bp = Blueprint("data", __name__, url_prefix="/api/data")


@data_bp.post("/upload")
@role_required("admin")
def upload():
    if "file" not in request.files:
        return fail("请选择要上传的 CSV 文件")
    f = request.files["file"]
    if not f.filename:
        return fail("文件名为空")
    if not f.filename.lower().endswith(".csv"):
        return fail("目前只支持 .csv 文件")

    raw = f.read()
    if not raw:
        return fail("文件内容为空")
    if len(raw) > 20 * 1024 * 1024:
        return fail("文件超过 20MB 限制")

    operator_id = session.get("user_id")
    try:
        df, enc = data_service.read_csv_bytes(raw)
        data_service.validate(df)
        df, stats = data_service.clean(df)
        inserted, skipped = data_service.import_dataframe(df, f.filename, operator_id)
        data_service.log_import(f.filename, "graduate", stats["raw"], inserted, skipped, "success", operator_id)
        return ok({
            "file_name": f.filename, "encoding": enc, "stats": stats,
            "inserted": inserted, "skipped": skipped,
        }, f"导入完成：新增 {inserted} 行，跳过重复 {skipped} 行")
    except ValueError as e:
        data_service.log_import(f.filename, "graduate", 0, 0, 0, "failed", operator_id, str(e))
        return fail(str(e))
    except Exception as e:
        data_service.log_import(f.filename, "graduate", 0, 0, 0, "failed", operator_id, str(e))
        return fail(f"导入失败：{e}", 500)


@data_bp.get("/imports")
@role_required("admin")
def imports():
    return ok(data_service.list_imports())


@data_bp.get("/overview")
@role_required("admin")
def overview():
    return ok(data_service.dataset_overview())
