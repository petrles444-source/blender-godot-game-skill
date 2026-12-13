---
name: character-motion-lab
description: Анимация персонажей Blender и Godot. Жесты, Tripo, Mixamo, ретаргетинг, IK, локти, опора стоп, поворот к собеседнику и покадровая проверка GLB.
---

# Анимация персонажей

В сцене дополни проверку [измерениями контакта и кадра](../godot-verify/references/toolkit.md). При проблеме на склейке записывай обе стороны перехода и видимость маркеров.

Для аудита весов, захвата и восстановления позы, проверки Rigify и измерения шага открой [операции с ригом](references/rig-check.md). Точка входа — [check_pose.py](scripts/check_pose.py). Перед оптимизацией деформируемого меша сохрани позу и исходные метрики. Для анализа геометрии используй инвентаризацию из `blender-game-optimization`.

Выбери минимальный путь по симптому. Зафиксируй исходный клип, момент дефекта, опору и то, что должно остаться неизменным. Сохрани тест отдельно от проекта.

| Ситуация | Действие |
|---|---|
| Надо только повернуть актёра | Измерь угол через [pose_probe.gd](scripts/pose_probe.gd) в игре. Сохрани позицию, масштаб и камеру. Перепекание лишнее. |
| FBX движется правильно, есть меш и совпадают UV | Перенеси материал с соответствующей модели, см. `blender-export-pipelines`. |
| FBX содержит только движение или позы покоя различаются | Проверь роли, перенеси движение на одетый риг и сравни с исходником. |
| Нужна небольшая реакция без клипа | Собери 2–5 опорных поз на роль по [примеру жеста](examples/guard.json). Проверь начало, акцент, возврат. |
| Руки или ноги должны держать контакт | Для фиксированной опоры используй [пример IK](examples/pilot.json). Для подвижной цели в Godot 4.6+ пригодится [limb_ik.gd](scripts/limb_ik.gd). |
| В GLB всё верно, в сцене сломано | Открой `godot-verify`. Проверь профиль импорта, RESET, AnimationTree, root motion и порядок модификаторов. |

## Запуск

Команды выполняй из каталога этого скилла через системный Python. Каждый запуск сборки пишет новую папку. Для другого окружения задай `BLENDER_EXE` и `GODOT_BIN`. Проверенные версии и происхождение методов — в [журнале](references/evidence.md).

```powershell
# Windows (PowerShell)
$model = "C:\work\character.glb"      # цель переноса
$clip = "C:\work\mixamo-idle.fbx"     # источник движения
$job = Join-Path $env:TEMP ("motion-" + [guid]::NewGuid())
python scripts/run.py --inspect --target "$model" --source "$clip" --out "$job/rig"
Get-Content "$job/rig/motion.json" -Encoding UTF8
```

```bash
# macOS / Linux
export BLENDER_EXE="/Applications/Blender.app/Contents/MacOS/Blender"
export GODOT_BIN="/Applications/Godot.app/Contents/MacOS/Godot"
model="/tmp/character.glb"      # цель переноса
clip="/tmp/mixamo-idle.fbx"     # источник движения
job="/tmp/motion-$(date +%s)"
python3 scripts/run.py --inspect --target "$model" --source "$clip" --out "$job/rig"
cat "$job/rig/motion.json"
```

По `source_range` выбери интервал. Проверь `meshes`, `roles`, `missing`, `unmapped`. Убедись, что выбран нужный клип. Примеры независимы, числа относятся к проверенным моделям.

```powershell
# $pilotModel / $sitting / $guard — свои пути к моделям и клипам из examples/*.json
python scripts/run.py --target "$model" --source "$clip" --start 1 --end 61 --out "$job/base" --soles --render
python scripts/run.py --target "$pilotModel" --source "$sitting" --recipe examples/pilot.json --out "$job/seat" --soles --blend --video
python scripts/run.py --target "$guard" --recipe examples/guard.json --end 91 --out "$job/idle" --soles --render
python scripts/run.py --verify "$job/idle"
python scripts/run.py --self-test
```

- По умолчанию Blender и Godot идут последовательно, два потока, лимит 300 кадров и 180 с на процесс. Для слабой машины попробуй `--threads 1` и короткий диапазон. При необходимости меняй `--max-frames` и `--timeout`. В Windows с psutil ограничивается и набор логических процессоров. Без psutil нет этого ограничения и замера памяти.
- Сначала проверь численно. `--render` добавляет шесть PNG, `--video` ещё и ролик H.264 через ffmpeg с libx264. Оба режима требуют графического сеанса. `--blend` сохраняет review.blend для ручной правки. Повторный `--verify` сравнивает motion.glb и motion.json, с `--render` обновляет кадры проверки.
- `MOTION_PASS` допустим только после проверки схемы JSON, непустого общего покрытия `xyz`/`wxyz`, конечных значений, ненулевых кватернионов, полного шага кадров/времени и как минимум двух отсчётов. Пустой, усечённый или одноточечный отчёт не является доказательством движения. Для отдельной позы используй инструмент проверки позы, а не `--verify` движения.
- [Метод, поля JSON и применение в Godot](references/method.md) описывают область применимости и единицы. В примерах абсолютные точки конкретной модели. Для новой модели измеряй их заново.

## Как принять результат

1. Сравни исходный характер движения, опорные фазы и силуэт в двух проекциях. Проверь запястья, направление сгиба, вес тела и прохождение одежды. Для быстрого события посмотри кадры вокруг максимального скачка.
2. Сверь `summary` и `run.json`. Успешный `MOTION_PASS` означает совпадение проверенных суставов с Blender в изолированном Godot. Анатомия, контакты и игровой монтаж требуют своих наблюдений.
3. При интеграции проверь тот же момент в настоящей сцене, включая переходы. Укажи интервал, видимый результат, измерение и оставшиеся ограничения. Если редактировали только клип, достаточно проверки клипа.
