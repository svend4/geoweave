# HeritageWeave

- Status: prototype
- Planned repository: svend4/heritageweave — not created yet
- Extraction wave: 1

## Назначение и граница

HeritageWeave восстанавливает рукописи, чертежи, архивные листы, фрески и
мозаики из повреждённых или разрозненных 2D-фрагментов. Он не является GIS и
не выполняет «автоматическую реставрацию» без проверяемой гипотезы и решения
специалиста.

Источник истины — исходный неизменяемый скан. Сборка является версией, а не
заменой источника.

## Доменная модель

- SourceLeaf: скан, IIIF canvas, разрешение, цветовой профиль, права и hash.
- Fragment: маска, локальная система координат и история выделения.
- InterfaceSignature: фактический край и независимые признаки.
- JoinHypothesis: трансформация, поканальные score, correspondences и residuals.
- ReconstructionBranch: совместимый набор стыков и порядок чтения.
- CuratorDecision: решение человека, комментарий и provenance.

## Решения о коде

- **Reuse:** canonical hash/JSON, stable ID, content-addressed assets, delta/replay
  и представление альтернатив из GeoWeave.
- **Adapt:** mutual top-k, compatibility graph, beam baseline, keypoints и
  DLT/RANSAC homography из исследовательских паттернов meta2.
- **Adapt:** semantic delta, gap-fill, late join и local rendering из infon.
- **Rewrite:** document coordinates, IIIF/ALTO import, OCR, reading order,
  деформация бумаги, цвет и повреждения.
- **Do not reuse:** B_virtual как геометрию, общий FD/IFS для всех краёв,
  некалиброванный rank average и gamma optimizer.

Прямое заимствование файлов допускается только после проверки их лицензий;
иначе алгоритм реализуется заново и проверяется собственными тестами.

## Инновационное ядро

Обратимая многоверсионная реставрация: система сохраняет top-k сборок, а каждый
стык доказывается раздельно четырьмя каналами — геометрия края, волокна/материал,
изображение/чернила и текст/порядок чтения. Отсутствующий канал не превращается
в нулевой score, а явно отмечается как unavailable.

Дополнительная идея — counterfactual view: интерфейс показывает, какое именно
наблюдение должно измениться, чтобы альтернативная сборка стала предпочтительной.

## Первый вертикальный MVP

1. Один публичный документ из 10–30 фрагментов и второй независимый набор для
   проверки переноса.
2. Импорт TIFF/PNG или IIIF, маски фрагментов и content hashes.
3. Фактические признаки каждого края, keypoint correspondences и homography.
4. Mutual top-k, greedy baseline и beam search; хранение трёх лучших ветвей.
5. Mosaic, graph стыков, confidence heatmap, alternatives и curator approval.
6. Экспорт IIIF Annotation, SVG/PNG preview и EvidenceBundle.

## Метрики и пороги отделения

Измеряются adjacency precision/recall, reprojection RMSE, seam Hausdorff,
OCR continuity, calibration/Brier score, доля принятых специалистом стыков и
время проверки. Репозиторий отделяется после двух лицензированных датасетов,
воспроизводимого baseline, экспертного протокола и отсутствия импорта внутренних
модулей GeoWeave.

## Навигация

[Исполняемый синтетический spike](spike/README.md) ·
[MVP-0 и границы](MVP.md) ·
[Протокол приёмки](ACCEPTANCE.md) ·
[Доменная модель](DOMAIN_MODEL.md) ·
[Реестр датасетов](DATASETS.md) ·
[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
