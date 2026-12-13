# Blender + Godot Game Skill · RU / EN

**9 агентских скиллов и 2 адаптивных шаблона для игрового пайплайна Blender → Godot.**
Проверено на Blender 5.2 и Godot 4.7.2 в Windows (13.12.2026). Для macOS/Linux ниже — инструкции по настройке путей и запуску; это не готовая проверенная Mac-версия и на macOS не прогонялось.

[![Skills CI](https://github.com/petrles444-source/blender-godot-game-skill/actions/workflows/skills-ci.yml/badge.svg)](https://github.com/petrles444-source/blender-godot-game-skill/actions/workflows/skills-ci.yml)

[English version →](README.en.md) · [Документация для агентов →](AGENTS.ru.md) · [Agent docs (EN) →](AGENTS.md)

Разработано:

1. **Codex GPT-6.3 Astra High** — самая сильная и умная модель на момент публикации
   (по оценке проекта; именно на ней собрана архитектура скиллов и проверки).
2. **OpenCode DeepSeek V4.1 Flash High** — вторая модель проекта: шаблоны, документация,
   прогоны и правки по результатам измерений.

---

## Зачем это

Перенос ассета из Blender в Godot ломается не на «сложной» части, а на скучной:
масштаб, пивот, опора стоп, единицы, материалы после экспорта, свет в другом рендерере.
Каждая такая ошибка стоит часа и находится глазами, а не числом.

Этот репозиторий закрывает три вещи:

1. **Скиллы** — короткие инструкции для агента: что измерить до правки, чем проверить
   после, как откатить. Не «советы по 3D», а последовательности с командами и порогами.
2. **Шаблоны** — рабочая сцена Blender и проект Godot, которые адаптируются под задачу
   параметрами, а не переписыванием. Оба проверяются headless-скриптом.
3. **Контракт проверки** — результат считается доказанным только числом, кадром или кодом
   возврата. «Выглядит нормально» в этом репозитории не является результатом.

Что это не даёт: готовых моделей, текстур и звука; автоматической публикации в магазины;
поддержки Blender 3.x и Godot 3.x (см. [ограничения](AGENTS.ru.md#11-ограничения)).

---

## Что внутри

| Скилл | Задача | Проверка |
|---|---|---|
| `blender-core` | Сцена, единицы, риг, габариты, безопасный запуск bpy | габариты и нижняя точка числом |
| `blender-export-pipelines` | GLB/FBX, Mixamo, перенос материалов, экспорт | `export_ok` и `published` в JSON |
| `blender-game-optimization` | Треугольники, текстуры, LOD, защита UV и силуэта | число треугольников и размер карт |
| `blender-pbr-materials` | PBR-карты, блики, альфа, запекание | слоты и карты после импорта |
| `blender-plaginy` | Аддоны: доступность операторов, чистка, UV | `hasattr` по RNA, а не по памяти |
| `character-motion-lab` | Ретаргетинг, жесты, IK, опора стоп, GLB | покадровый замер подошв |
| `godot-4-api-pitfalls` | Ошибки GDScript и Godot 4 после 3.x | `--check-only` и таблица замен |
| `godot-lighting-environment` | Экспозиция, тени, ночь, туман, рендереры | контрольный кадр при одном свете |
| `godot-verify` | Сцена в игре: NPC, камера, кат-сцены, импорт | протокол доказательств, а не скриншот |

Шаблоны:

- `templates/godot` — адаптивный HUD на якорях, 3D-сцена, headless-проверка `check.gd`.
- `templates/blender` — `build_scene.py` (параметры: рост, масштаб единиц) и `measure.py`
  (JSON: габариты, нижняя точка, треугольники).

---

## Быстрый старт

Команды Windows (PowerShell) проверены на этой машине. Блоки macOS (bash/zsh) — инструкции по настройке путей и запуску, не проверенный Mac-релиз. Linux — как macOS, с путём к Blender/Godot вашей установки.

### 1. Скиллы в OpenCode

```powershell
# Windows (PowerShell)
git clone https://github.com/petrles444-source/blender-godot-game-skill.git
cd blender-godot-game-skill
Copy-Item -Recurse .\skills\* "$env:USERPROFILE\.config\opencode\skills\"
```

```bash
# macOS / Linux
git clone https://github.com/petrles444-source/blender-godot-game-skill.git
cd blender-godot-game-skill
mkdir -p ~/.config/opencode/skills
cp -R skills/* ~/.config/opencode/skills/
```

Перезапусти OpenCode и проверь, что скиллы видны:

```bash
opencode api skill.list
```

### 2. Скиллы в Codex

```powershell
# Windows (PowerShell)
Copy-Item -Recurse .\skills\* "$env:USERPROFILE\.codex\skills\"
```

```bash
# macOS / Linux
mkdir -p ~/.codex/skills
cp -R skills/* ~/.codex/skills/
```

### 3. Шаблон Godot

Открой папку `templates/godot` в Godot 4.3+ и нажми F5. Проверка без окна:

```powershell
# Windows (PowerShell)
$godot = "C:\path\to\Godot_v4.x-stable_win64_console.exe"
& $godot --headless --path .\templates\godot --script res://scripts/check.gd
```

```bash
# macOS
godot="/Applications/Godot.app/Contents/MacOS/Godot"
"$godot" --headless --path ./templates/godot --script res://scripts/check.gd
```

Ожидаемый результат: JSON с `"ok": true`, код возврата 0.

### 4. Шаблон Blender

```powershell
# Windows (PowerShell)
$blender = "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
& $blender -b --factory-startup --python .\templates\blender\build_scene.py -- --out "$env:TEMP\scene.blend" --target-height 1.8
& $blender -b "$env:TEMP\scene.blend" --factory-startup --python .\templates\blender\measure.py
```

```bash
# macOS
blender="/Applications/Blender.app/Contents/MacOS/Blender"
"$blender" -b --factory-startup --python ./templates/blender/build_scene.py -- --out /tmp/scene.blend --target-height 1.8
"$blender" -b /tmp/scene.blend --factory-startup --python ./templates/blender/measure.py
```

Ожидаемый результат: строка `@@JSON@@` с `"height_m": 1.8` и `"bottom_z": 0.0`.

---

## Расширение для получения моделей

Для подготовки исходных ассетов: [3D Model Downloader в Chrome Web Store](https://chromewebstore.google.com/detail/dgbciehalonnnehdbodnhmhkpbmllghm?utm_source=item-share-cb).
Помогает сохранять доступные браузеру модели со страниц Tripo и Meshy AI; поддерживает
GLB, FBX, OBJ и STL.

---

## Проверки и готовый архив

GitHub Actions запускает быстрый аудит структуры, YAML-заголовков скиллов и workflow,
локальных ссылок, JSON и синтаксиса Python. Затем он собирает оба шаблона на зафиксированных
Blender 5.2.3 и Godot 4.7.2, проверяет синтаксис всех GDScript-файлов и выполняет
короткую проверку IK Blender → Godot. При успехе
workflow прикладывает ZIP скиллов и шаблонов к запуску проверки на 30 дней. Публикация
релизов и запись в репозиторий не выполняются.

Те же проверки можно запустить локально:

```powershell
python -m pip install -r requirements-ci.txt
python .\tools\validate_repo.py
ruff check --output-format=concise --no-fix --select E4,E7,E9,F,A001,A002 skills templates tools
python .\tools\engine_smoke.py --blender $blender --godot $godot --work-dir "$env:TEMP\skill-smoke"
python .\tools\build_bundle.py --out "$env:TEMP\blender-godot-game-skill.zip"
```

`build_bundle.py` формирует детерминированный ZIP: одинаковое содержимое исходников даёт
одинаковый SHA-256. В архив входят инструкции, скиллы и шаблоны; кэши редакторов и
временные результаты исключены.

---

## Документация для агентов

- [AGENTS.ru.md](AGENTS.ru.md) — русская версия: контракты скиллов, предусловия,
  протокол проверки, таксономия отказов, процедура правки.
- [AGENTS.md](AGENTS.md) — the same in English.

Документация написана сухим языком: определения, входы и выходы, числа, условия отказа.
Она не пересказывает скиллы, а задаёт рамку: когда скилл обязателен, что считается
доказательством и что делать, когда инструмента нет.

---

## Лицензия и происхождение

MIT — см. [LICENSE](LICENSE). Часть материалов адаптирована из открытых наборов
агентских скиллов под MIT; источники перечислены в [NOTICE.md](NOTICE.md).
Торговые марки Blender и Godot принадлежат их владельцам; репозиторий с ними не связан.
