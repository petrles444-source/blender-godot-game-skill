# Godot. Инструменты сборки и проверки сцены

Запуск из каталога godot-verify. Скрипты находятся рядом со скиллом. Подставь путь к консольному движку и проект.

- Windows (PowerShell): `$engine = "C:\path\to\Godot_v4.x-stable_win64_console.exe"`; `$project = "C:\path\to\project"`
- macOS (bash/zsh): `engine="/Applications/Godot.app/Contents/MacOS/Godot"`; `project="/path/to/project"`

Проверено на Godot 4.7.2 (Windows). На macOS используй тот же headless-бинарник Godot.app; команды `--headless --path ... --script ...` одинаковые, меняются только путь и синтаксис оболочки.

## Найти зависимости и крупные файлы

```powershell
$job = Join-Path $env:TEMP ("stage-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $job | Out-Null
python scripts/project_scan.py "$project" --entry res://scenes/business_meeting.tscn --out "$job/scan.json"
if ($LASTEXITCODE) { throw 'Check project and entry' }
$r = Get-Content "$job/scan.json" -Raw -Encoding utf8 | ConvertFrom-Json
$r.entry_resources | Select-Object -First 10 path,bytes
$r.unresolved | Where-Object from_entry
$r.duplicates
```

Без --entry начинается с project.godot. Отчёт охватывает исходники с пропуском .godot, скрытых каталогов, .gdignore, соседних проектов и импортных метаданных. Скрипт читает буквальные res:// в распространённых текстовых форматах. Строка в справке аддона может дать ложную тревогу. Динамические пути, uid://, относительные и бинарные зависимости могут отсутствовать. Для подтверждения открыть реальный вызов и ресурс в движке. По одному отсутствию ссылки ничего не удалять. Показываются файлы с одинаковым SHA-256 от 1 МиБ, порог задаёт --hash-min-mib. Размер сборки измерять отдельным экспортом.

## Собрать комнату и проверить опоры

```powershell
'config_version=5' | Set-Content "$job/project.godot" -Encoding ascii
& $engine --headless --path "$job" --quit-after 20 --script "$PWD/scripts/room_builder.gd" -- "$job/room.tscn" 7 6 3 1.2 2.2
& $engine --headless --path "$job" --quit-after 20 --script "$PWD/scripts/stage_test.gd"
```

Проверить нулевой код каждого процесса и строки ROOM_PASS и STAGE_PROBE_PASS. Размеры задают внутреннюю ширину, глубину, высоту, ширину и высоту проёма в единицах сцены. Пол Y=0, вход со стороны +Z. ActorA и ActorB обращены друг к другу локальной осью −Z. CameraMark задаёт позицию. Проверка повторно загружает сцену и проверяет лучами проём, стену и пол. Для реального контроллера сверить диаметр капсулы, рост и проход с движением. Комната — прототип. Поместить экземпляр одной веткой, PreviewLight отключить при замене на свет проекта.

## Проверить кадр, взгляд, пол, склейку и размер LOD

В тестовой копии подключить [stage_probe.gd](../scripts/stage_probe.gd) через preload из res:// либо load с абсолютным путём. Для поворота задать два ориентира на актёре и цель. Для анимированных плеч см. character-motion-lab. Снимать значения после применения анимации и трансформаций. Физические запросы вызывать в _physics_process. Ниже фрагмент для раннера с заданными ссылками.

```gdscript
var skip: Array[RID] = [actor.get_rid()]
var origin := chest.global_position
var aim := Probe.facing(origin, ahead.global_position - origin, target.global_position)
var sole := Probe.contact(get_world_3d(), heel.global_position, floor_mask, skip, 1.5)
var shot := Probe.shot(camera, target.global_position, obstacle_mask, skip)
var size := Probe.framing(camera, corners_world)
print(JSON.stringify([aim, sole, shot, size]))
```

- actor в примере — CollisionObject3D. В skip добавить тела самого актёра и цели. Маски задать по слоям проекта. Передай `expected_support`, если известна допустимая поверхность. Результат возвращает найденный collider и `support_matches`, но не переносит актёра автоматически. Положительный gap_y означает зазор. При no_ground проверить `reach`, слой и координаты `ray_from`/`ray_to`. Луч проверяет физическую коллизию. Смещение вершин шейдером требует сравнения с изображением.
- yaw_rad даёт поправку в горизонтальной плоскости в мировых координатах. Не прибавлять её вслепую к локальному углу под повёрнутым родителем. После правки проверить сохранение XYZ, повторить замер и открыть кадр.
- shot проверяет точку и физическое перекрытие. Для маски 0 перекрытие не вычисляется. Снимать голову, корпус и стопы с активной камеры. Проверить кадры вокруг перехода. Вызов `Probe.transition(prev_pos, pos, seconds, speed_limit, prev_shot, shot)` отмечает скачок при превышении заданной скорости и попадании в кадр хотя бы одной из граничных точек. Не учитывает траекторию между замерами. Смена камеры требует сверки с фактически отрисованными кадрами.
- corners_world — PackedVector3Array из мировых углов границ объекта. `span_px` даёт верхнюю оценку по проекции углов в пикселях указанного viewport. Результат включает путь viewport и флаг `camera_is_current`. Неактивную камеру нельзя считать размером игрового кадра без отдельной пометки. При обрезке или масштабировании viewport использовать фактическое покрытие на скриншоте. Для LOD брать ближайший допустимый кадр с учётом зума. Готовое число передать в --review-px в blender-game-optimization.
