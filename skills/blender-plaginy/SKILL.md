---
name: blender-plaginy
description: Диагностика аддонов Blender, доступности операторов чистки, UV и моделирования в текущем профиле.
---

# Плагины Blender 5.2

Инвентаризация ниже — снимок конкретного профиля. Сначала проверь версию, регистрацию оператора через get_rna_type(), затем poll() в нужном режиме и контексте. В чистом фоновом процессе пользовательские расширения могут отсутствовать. Различай отсутствие регистрации и неподходящий контекст. Не переустанавливай аддон при ошибке контекста. Пробу выполняй на одном дубликате с независимым мешем. Проверяй UV, силуэт и число материалов.

Blender 5.2.3 LTS. Всё проверено на нём 29.11.2026 headless-прогоном,
а не взято из описаний на сайтах.

| Плагин | Ид | Состояние | Зачем |
|---|---|---|---|
| Bonsai (IFC) | `bl_ext.blender_org.bonsai` | работает | стены, плиты, двери как IFC |
| UVgami Lite | `bl_ext.blender_org.uvgami` | работает | развёртка в один клик |
| Zen UV | `bl_ext.user_default.ZenUV` | работает, 178 операторов | швы, pack, стеки |
| NS Toolkit | `bl_ext.blender_org.ns_toolkit_mesh_cleanup_pro` | работает | топология, tri-to-quad+merge |
| Tidy Monkey | `bl_ext.user_default.tidy_monkey` | работает | beautify, чистка, экспорт |
| 3D Model Optimizer | `bl_ext.user_default.blender_model_optimizer` | работает | анализ мешей и пробные правки на копии |
| Sverchok | `sverchok` (legacy) | работает после правки | нодовые паттерны |
| Archipack | — | НЕ работает | мёртв на 5.2 |

## Кто за что

- Для новой развертки без готовой текстуры подходят `uv.zenuv_auto_seams`, `uv.zenuv_unwrap` и `uv.zenuv_pack`. UVgami предоставляет `uvgami.unwrap_island` и `uvgami.pack`. У текстурированного меша сначала проверь существующий атлас.
- После булевых `ns_toolkit.highlight_topology` помогает найти проблемный участок. `object.tris_to_quads_merge` пробуй на выбранной области копии.
- Для меша из генератора начни с `ai_optimizer.analyze_mesh` и ручного просмотра. `remove_small_pieces`, `fix_geometry` и `decimate` испытывай по одному на копии по процедуре из `blender-game-optimization`. Мелкая отдельная деталь может быть тросом, стойкой или частью оконной рамы. После пробного экспорта проверь материал и силуэт в движке.
- `cleanup.beautify` и `cleanup.cleantextures` меняют модель или привязки текстур. Применяй их для конкретной причины на копии и сверяй результат.
- Архитектура: `bim.create_project`, `bim.draw_slab_from_wall`, `bim.add_door`,
  `bim.assign_material_to_selected`. Всего 1310 операторов `bim.*` — не угадывай,
  отфильтруй: `[o for o in dir(bpy.ops.bim) if 'wall' in o]`.

## Проверить, что жив

```
blender -b --python-expr "import bpy;print(bpy.ops.uv.zenuv_unwrap.get_rna_type().identifier)"
```

`hasattr(bpy.ops.uv, 'netakogo')` всегда True: Blender не проверяет имя, пока
оператор не вызовут. Спрашивай RNA (`get_rna_type()`), иначе «плагин жив» —
это выдумка.

## Установка

```
blender --command extension install bonsai -e
blender --command extension install-file X.zip -r user_default -e
# только bl_info, без blender_manifest.toml: папкой в ...\5.2\scripts\addons
```

## Грабли

1. Онлайн-доступ выключен по умолчанию: `install` падает с «требуется доступ в
   Интернет». Включить `system.use_online_access = True` + `save_userpref()`.
2. Открытый Blender затирает настройки: `-e` из CLI держится, только пока GUI
   закрыт. Включай при закрытом.
3. Bonsai без `ifcopenshell`: колёса не встали. `extension remove bonsai` +
   `install bonsai -e`; пакеты лягут в `extensions\.local\lib\python3.13\site-packages`.
4. Archipack мёртв: свободная 1.3.8 (2020) падает на `bgl`, в 5.x его удалили.
   То же ловил и PRO (issue #453), лечится только свежим релизом.
5. Sverchok 1.4.0 падал на 5.2. Правка двух файлов: `utils/context_managers.py`
   (sv_preferences отдаёт заглушку, пока нет настроек) и `ui/sv_IO_panel.py`
   (убран `PointerProperty` у оператора). Переустановка правки стирает.
6. Tidy Monkey печатает `ERROR ... EXPORT_OT_operator` на каждом старте —
   двойная регистрация внутри аддона, на работу не влияет.
7. NS Toolkit не выключался: `scene_update_pre` удалён в 5.x. Поправлено в его
   `__init__.py`.
8. Ид расширения ≠ имя папки: Zen UV зовётся `ZenUV`, иначе «No module named».
9. Операторы Zen UV в `uv.*`, а не `zenuv.*`: `bpy.ops.uv.zenuv_unwrap()`.
