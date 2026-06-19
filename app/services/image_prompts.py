"""画像編集用プロンプト構築（ImageEditPage 系）

routers/image.py から抽出したプロンプト組み立てのドメインロジック。
除去・写真加工・製品変更・素材変更の各プロンプトを構築する。
"""
from __future__ import annotations

import json


def _bbox_location_phrase(bbox: str) -> str:
    """bbox（相対座標 JSON）から位置の英語表現（"top-left" 等）を返す

    bbox が空・不正な場合は空文字を返す。
    """
    if not bbox.strip():
        return ""
    try:
        b = json.loads(bbox)
        cx = b["x"] + b["w"] / 2
        cy = b["y"] + b["h"] / 2
    except (ValueError, TypeError, KeyError):
        return ""
    h_pos = "left" if cx < 0.33 else ("center" if cx < 0.67 else "right")
    v_pos = "top" if cy < 0.33 else ("middle" if cy < 0.67 else "bottom")
    return f"{v_pos}-{h_pos}"


def build_removal_prompt(source_product: str, bbox: str) -> str:
    """対象オブジェクト除去（STEP1）のプロンプトを構築する"""
    target_desc = f'the "{source_product.strip()}"' if source_product.strip() else "the furniture or object"
    location = _bbox_location_phrase(bbox)
    location_desc = f" in the {location} area" if location else ""
    return (f"Remove {target_desc}{location_desc} from the scene completely. "
            "Fill the empty space naturally with the surrounding floor, wall, and background, "
            "as if the object was never there. Seamlessly match existing floor texture, wall color, lighting. "
            "Do NOT add any new furniture or objects. "
            "STRICT CONSTRAINTS: Do NOT remove or alter any architectural elements "
            "(glass walls, partitions, windows, doors, columns, structural walls). "
            "Keep all other furniture and objects exactly as they are.")


def build_image_fix_prompt(instruction: str) -> str:
    """写真加工（sales_image_fix）のプロンプトを構築する"""
    base = ("You are a professional product photographer and image retoucher. "
            "Please enhance and improve this office furniture product image for professional use. "
            "Improve brightness/contrast/color, enhance sharpness, clean up background, "
            "remove blemishes/reflections, ensure product is focal point. "
            "STRICT CONSTRAINTS: Do NOT remove or alter architectural elements. "
            "Do NOT change room layout or camera angle. "
            "Do NOT add or remove furniture not mentioned.\n")
    if instruction.strip():
        base += f"\nAdditional instructions: {instruction.strip()}\n"
    base += "\nGenerate an improved, professional version of this product image."
    return base


def build_image_swap_prompt(target_product: str, instruction: str, source_product: str = "",
                            bbox: str = "", has_target_image: bool = False,
                            target_description: str = "") -> str:
    """製品変更（sales_image_swap）のプロンプトを構築する"""
    source_parts = []
    if source_product.strip():
        source_parts.append(f'"{source_product.strip()}"')
    location = _bbox_location_phrase(bbox)
    if location:
        source_parts.append(f"located in the {location} area of the image")
    source_desc = ("the item " + " ".join(source_parts)) if source_parts else "the main piece of furniture/product"
    if target_description.strip():
        replacement_desc = target_description.strip()
        if target_product.strip():
            replacement_desc += f". Additional specification: {target_product.strip()}"
    elif has_target_image:
        replacement_desc = "the product shown in the second image"
        if target_product.strip():
            replacement_desc += f" ({target_product.strip()})"
    else:
        replacement_desc = target_product or "a modern, stylish office furniture piece"
    base = ("You are an interior design visualization expert. "
            f"In this office scene image, please replace {source_desc} with {replacement_desc}.\n\n"
            "Requirements: Keep room layout/composition/camera angle. Maintain lighting/shadows/perspective. "
            "Replacement product should fit naturally.\n\n"
            "STRICT CONSTRAINTS: Do NOT remove/alter architectural elements (glass walls, partitions, windows, "
            "doors, columns, ceilings, floors, structural walls). Only the specified item should change.\n")
    if instruction.strip():
        base += f"\nAdditional instructions: {instruction.strip()}\n"
    base += "\nGenerate the modified scene with only the specified product replacement applied."
    return base


def build_material_change_prompt(target_description: str = "", instruction: str = "",
                                 source_product: str = "", bbox: str = "",
                                 has_target_image: bool = False) -> str:
    """素材変更（sales_material_change）のプロンプトを構築する"""
    source_parts = []
    if source_product.strip():
        source_parts.append(f'"{source_product.strip()}"')
    location = _bbox_location_phrase(bbox)
    if location:
        source_parts.append(f"located in the {location} area of the image")
    source_desc = ("the surface " + " ".join(source_parts)) if source_parts else "the main surface"
    if has_target_image and target_description:
        material_desc = target_description.strip()
    elif has_target_image:
        material_desc = "the color, material, and texture shown in the second reference image"
    elif target_description.strip():
        material_desc = target_description.strip()
    else:
        material_desc = "a neutral, professional material"
    base = ("You are an interior design visualization expert. "
            f"In this image, change the color, material, and texture of {source_desc} to: {material_desc}.\n\n"
            "CRITICAL RULES: Change ONLY surface appearance. Do NOT change shape or form. "
            "Do NOT replace or remove furniture or architectural elements. "
            "Keep overall composition, lighting, shadows, perspective exactly the same.\n")
    if instruction.strip():
        base += f"\nAdditional instructions: {instruction.strip()}\n"
    base += "\nApply only the surface material/color change as described."
    return base
