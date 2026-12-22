"""
AŞAMA 10a - Taranmış modelden sentetik ürün fotoğrafları (Blender)
==================================================================

NE YAPAR?
    Google Scanned Objects'teki (GSO, CC BY 4.0, Google Research) dokulu bir taramayı sade
    beyaz zeminde, ürünün çevresinde iki yükseklikte (varsayılan 18 + 18 = 36 kare) render
    eder ve her karenin GERÇEK kamera pozunu kaydeder.

NEDEN?
    ABO'da ayakkabı yok. GSO'da gerçek mesh elimizde olduğu için yalnızca kameraları değil,
    ürettiğimiz yüzeyin doğruluğunu da ölçebiliriz. Görüntüler sentetiktir: ışık tekdüze,
    bulanıklık ve gürültü yok. Sonuçlar gerçek fotoğraflarla aynı şey değildir.

ÇIKTI (klasör):
    00.jpg ... 35.jpg   önce alçak halka (azimut sırasıyla), sonra yüksek halka
    pozlar.json         K (piksel), her kare için dünya->kamera R ve t (OpenCV kuralı:
                        x sağ, y aşağı, z ileri), kamera merkezi C, yükseklik ve azimut açısı
                        ve mesh'in yolu. Dünya = GSO mesh'inin kendi koordinatları (metre).

KAMERA DÖNÜŞÜMÜ:
    Blender kamerası -Z yönüne bakar, yukarısı +Y'dir. OpenCV kamerası +Z'ye bakar, aşağısı
    +Y'dir. Bu yüzden R_cv = diag(1, -1, -1) · R_blender(dünya->kamera).

Çalıştırma (Blender içinde, arayüzsüz):
    tools/blender-5.3.1-windows-x64/blender.exe -b --factory-startup -P scripts/10_gso_render.py -- \
        --model data/gso/<ad> --cikti data/gso_render/<ad> [--boyut 1024] [--azimut 18] [--kare 0,1,2]
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

YUKSEKLIK_DER = (20.0, 45.0)   # iki halka: ürün kartı çekimine benzer alçak ve tepeden bakış
ODAK_MM, SENSOR_MM = 50.0, 36.0
DOLULUK = 0.95                 # nesnenin sınır küresi görüntünün bu oranını kaplasın


def argumanlar():
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--cikti", required=True)
    p.add_argument("--boyut", type=int, default=1024)
    p.add_argument("--azimut", type=int, default=18, help="halka başına kare")
    p.add_argument("--kare", default="", help="yalnızca bu kareler (deneme için), ör. 0,9,18")
    p.add_argument("--motor", default="BLENDER_EEVEE", choices=["BLENDER_EEVEE", "CYCLES"])
    return p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])


def sahne_kur(model: Path, boyut: int, motor: str):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sahne = bpy.context.scene
    # GSO OBJ zaten Z-yukarı: eksen çevirisi yapmadan içe al ki dünya = mesh koordinatları olsun
    bpy.ops.wm.obj_import(filepath=str(model / "meshes/model.obj"), forward_axis="Y", up_axis="Z")
    nesne = next(o for o in sahne.objects if o.type == "MESH")
    # MTL dokuyu meshes/ altında arar; gerçek yeri materials/textures/
    doku = bpy.data.images.load(str(model / "materials/textures/texture.png"))
    for malz in nesne.data.materials:
        ag = malz.node_tree
        ilke = next(n for n in ag.nodes if n.type == "BSDF_PRINCIPLED")
        dn = next((n for n in ag.nodes if n.type == "TEX_IMAGE"), None) or ag.nodes.new("ShaderNodeTexImage")
        dn.image = doku
        ag.links.new(dn.outputs["Color"], ilke.inputs["Base Color"])
        ilke.inputs["Roughness"].default_value = 0.8
        ilke.inputs["Specular IOR Level"].default_value = 0.2

    # ışık: yumuşak ortam ışığı + üstten bir alan ışığı. Arka plan saydam render edilir, sonra beyaz
    # zemine bindirilir; böylece zemin tam beyaz (255) kalırken ürün aşırı parlamaz
    dunya = bpy.data.worlds.new("beyaz")
    dunya.use_nodes = True  # Blender 6.0 öncesi gerekli
    arka = dunya.node_tree.nodes["Background"]
    arka.inputs["Color"].default_value = (1, 1, 1, 1)
    arka.inputs["Strength"].default_value = 0.6
    sahne.world = dunya
    isik = bpy.data.objects.new("isik", bpy.data.lights.new("isik", "AREA"))
    isik.data.energy, isik.data.size = 12.0, 1.0
    isik.location = (0.3, -0.3, 0.8)
    isik.rotation_euler = (math.radians(35), 0, math.radians(45))
    sahne.collection.objects.link(isik)

    sahne.render.engine = motor
    if motor == "CYCLES":
        sahne.cycles.samples, sahne.cycles.use_denoising = 64, True
    else:
        sahne.eevee.taa_render_samples = 32
    sahne.view_settings.view_transform = "Standard"   # beyaz arka plan tam 255 kalsın (maske için)
    sahne.render.resolution_x = sahne.render.resolution_y = boyut
    sahne.render.resolution_percentage = 100
    sahne.render.film_transparent = True
    sahne.render.image_settings.file_format = "PNG"
    sahne.render.image_settings.color_mode = "RGBA"

    kam = bpy.data.objects.new("kamera", bpy.data.cameras.new("kamera"))
    kam.data.lens, kam.data.sensor_width, kam.data.sensor_fit = ODAK_MM, SENSOR_MM, "HORIZONTAL"
    kam.data.clip_start, kam.data.clip_end = 0.01, 100
    sahne.collection.objects.link(kam)
    sahne.camera = kam
    return sahne, nesne, kam


def beyaza_bindir(png: Path, jpg: Path) -> None:
    """Saydam PNG'yi beyaz zemine bindirip JPEG yazar (Blender'ın kendi numpy'si ile)."""
    import numpy as np
    g = bpy.data.images.load(str(png))
    w, h = g.size
    p = np.empty(w * h * 4, np.float32)
    g.pixels.foreach_get(p)
    p = p.reshape(-1, 4)
    p[:, :3] = p[:, :3] * p[:, 3:] + (1 - p[:, 3:])   # Blender PNG'yi düz (premultiplied olmayan) alfa ile okur
    p[:, 3] = 1
    g.pixels.foreach_set(p.ravel())
    g.file_format, g.filepath_raw = "JPEG", str(jpg)
    bpy.context.scene.render.image_settings.quality = 95
    g.save_render(str(jpg))
    bpy.data.images.remove(g)
    png.unlink()


def main():
    a = argumanlar()
    model, cikti = Path(a.model).resolve(), Path(a.cikti).resolve()
    cikti.mkdir(parents=True, exist_ok=True)
    sahne, nesne, kam = sahne_kur(model, a.boyut, a.motor)

    koseler = [nesne.matrix_world @ Vector(k) for k in nesne.bound_box]
    merkez = sum(koseler, Vector()) / 8
    yaricap = max((k - merkez).length for k in koseler)
    yarim_gorus = math.atan(SENSOR_MM / 2 / ODAK_MM)
    uzaklik = yaricap / math.sin(yarim_gorus * DOLULUK)
    f_px = ODAK_MM / SENSOR_MM * a.boyut
    K = [[f_px, 0, a.boyut / 2], [0, f_px, a.boyut / 2], [0, 0, 1]]

    secili = {int(x) for x in a.kare.split(",") if x != ""}
    kareler, no = [], 0
    for yukseklik in YUKSEKLIK_DER:
        for i in range(a.azimut):
            azimut = 360.0 * i / a.azimut
            if secili and no not in secili:
                no += 1
                continue
            e, z = math.radians(yukseklik), math.radians(azimut)
            kam.location = merkez + uzaklik * Vector((math.cos(e) * math.cos(z), math.cos(e) * math.sin(z), math.sin(e)))
            kam.rotation_euler = (merkez - kam.location).to_track_quat("-Z", "Y").to_euler()
            bpy.context.view_layer.update()
            dk = kam.matrix_world.inverted()                      # dünya -> Blender kamera
            R = Matrix(((1, 0, 0), (0, -1, 0), (0, 0, -1))) @ dk.to_3x3()
            t = Matrix(((1, 0, 0), (0, -1, 0), (0, 0, -1))) @ dk.to_translation()
            ad = f"{no:02d}.jpg"
            sahne.render.filepath = str(cikti / f"_{no:02d}.png")
            bpy.ops.render.render(write_still=True)
            sahne.render.image_settings.file_format = "JPEG"
            beyaza_bindir(cikti / f"_{no:02d}.png", cikti / ad)
            sahne.render.image_settings.file_format = "PNG"
            sahne.render.image_settings.color_mode = "RGBA"   # JPEG'e geçiş RGB'ye çevirmişti
            kareler.append({"ad": ad, "R": [list(r) for r in R], "t": list(t), "C": list(kam.location),
                            "yukseklik": yukseklik, "azimut": azimut})
            print(f"kare {ad} yükseklik {yukseklik:.0f}° azimut {azimut:.0f}°", flush=True)
            no += 1

    (cikti / "pozlar.json").write_text(json.dumps({
        "kaynak": "Google Scanned Objects (CC BY 4.0, Google Research)", "model": model.name,
        "mesh": str(model / "meshes/model.obj"), "boyut": a.boyut, "K": K, "merkez": list(merkez),
        "yaricap": yaricap, "uzaklik": uzaklik, "motor": a.motor, "kareler": kareler},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print("bitti", len(kareler), "kare", flush=True)


if __name__ == "__main__":
    main()
