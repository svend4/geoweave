# BioWeave

- Status: charter
- Planned repository: svend4/bioweave — not created yet
- Extraction wave: 3

## Назначение и граница

BioWeave — исследовательская система для сборки и регистрации микроскопических
или патологических изображений с сохранением неопределённости. Она не делает
диагноз, не является медицинским изделием и не должна использоваться для
клинического решения без отдельной регулируемой разработки и валидации.

## Доменная модель

- Specimen: de-identified образец, preparation и consent/data policy.
- Acquisition: прибор, objective, pixel size, channels/stains и calibration.
- ImageTile: immutable OME-TIFF/DICOM asset, mask, QC и hash.
- TransformHypothesis: rigid/affine/non-rigid transform и covariance/uncertainty.
- MosaicBranch: совместимая версия регистрации.
- AnalysisClaim: производный результат, model/version и lineage входов.

## Решения о коде

- **Reuse:** canonical hash, provenance, delta/replay, alternatives и confidence
  presentation из GeoWeave.
- **Adapt:** keypoints, DLT/RANSAC homography, candidate graph и top-k из meta2.
- **Rewrite:** OME metadata, stain/channel registration, non-rigid transforms,
  batch correction, specimen lineage, biomedical QC и privacy layer.
- **Do not reuse:** synthetic B_virtual, generic average score и любые
  неподтверждённые биологические priors.

## Инновационное ядро

Uncertainty-preserving transform graph хранит не только итоговый warp, но и
ошибку calibration, pairwise registration и global optimization. Производный
analysis claim наследует lineage и uncertainty всех преобразований. Спорные
участки могут одновременно принадлежать нескольким mosaic branches.

## Первый вертикальный MVP

1. Два открытых de-identified набора tiled microscopy одного типа.
2. OME-TIFF ingest, metadata validation, hashes и channel-aware QC.
3. Keypoint/phase-correlation baselines и pairwise transform hypotheses.
4. Global pose graph, alternatives и landmark-based human review.
5. Mosaic, residual/uncertainty maps и transform history.
6. OME-compatible export и EvidenceBundle без прямых идентификаторов.

## Метрики, безопасность и отделение

Измеряются landmark registration error, overlap Dice, seam residual, calibration,
replicate stability, batch/subgroup performance и human correction rate. Нужны
внешний dataset, независимая научная проверка, privacy impact assessment,
model/data cards и чёткая маркировка research-only до любого отделения.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
