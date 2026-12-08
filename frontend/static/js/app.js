async function readOcrResponse(response, fallbackMessage) {
  const body = await response.text();
  let result = {};

  if (body.trim()) {
    try {
      result = JSON.parse(body);
    } catch {
      throw new Error(
        `The server returned an unreadable response (HTTP ${response.status}).`
      );
    }
  } else {
    throw new Error(
      `The server returned an empty response (HTTP ${response.status}). Check the application server logs and try again.`
    );
  }

  if (!response.ok) {
    throw new Error(result.detail || fallbackMessage);
  }
  return result;
}

const sessionList = document.querySelector("#session-list");
          const message = document.querySelector("#message");
          const sessionForm = document.querySelector("#session-form");
          const sessionName = document.querySelector("#session-name");
          const commandSessionPanel = document.querySelector("[data-command-session-panel]");
          const deleteActiveSessionButton = document.querySelector("#delete-active-session-button");

          const uploadForm = document.querySelector("#upload-form");
          const uploadMessage = document.querySelector("#upload-message");
          const uploadSession = document.querySelector("#upload-session");
          const imageFiles = document.querySelector("#image-files");
          const uploadedImages = document.querySelector("#uploaded-images");
          const deleteCollectionButton =
            document.querySelector("#delete-collection-button");
          const comparisonPanel = document.querySelector("#comparison-panel");
          const comparisonEmptyState = document.querySelector("#comparison-empty-state");
          const comparisonSummary = document.querySelector("#comparison-summary");
          const comparisonSummaryTitle = document.querySelector("#comparison-summary-title");
          const comparisonSummaryCount = document.querySelector("#comparison-summary-count");
          const comparisonSummaryNote = document.querySelector("#comparison-summary-note");
          const referenceImage = document.querySelector("#reference-image");
          const referencePreview =
            document.querySelector("#reference-preview");
          const referencePreviewCaption =
            document.querySelector("#reference-preview-caption");
          const comparisonMessage = document.querySelector("#comparison-message");
          const confirmReferenceButton =
            document.querySelector("#confirm-reference-button");
          const referenceConfirmationMessage =
            document.querySelector("#reference-confirmation-message");
          const compareSelectedButton =
            document.querySelector("#compare-selected-button");
          const selectedComparisonCount =
            document.querySelector("#selected-comparison-count");
          const batchComparisonResults =
            document.querySelector("#batch-comparison-results");
          const findDuplicatesButton =
            document.querySelector("#find-duplicates-button");
          const duplicatePanel = document.querySelector("#duplicate-panel");
          const duplicateMessage = document.querySelector("#duplicate-message");
          const duplicateResults = document.querySelector("#duplicate-results");
          const ocrPanel = document.querySelector("#ocr-panel");
          const ocrForm = document.querySelector("#ocr-form");
          const ocrImage = document.querySelector("#ocr-image");
          const ocrLanguage = document.querySelector("#ocr-language");
          const ocrButton = document.querySelector("#ocr-button");
          const ocrMessage = document.querySelector("#ocr-message");
          const ocrResults = document.querySelector("#ocr-results");
          const ocrConfidence = document.querySelector("#ocr-confidence");
          const ocrConfidenceScore = document.querySelector("#ocr-confidence-score");
          const ocrText = document.querySelector("#ocr-text");
          const ocrUncertainWords =
            document.querySelector("#ocr-uncertain-words");
          const ocrOfficialPanel = document.querySelector("#ocr-official-panel");
          const ocrOfficialForm = document.querySelector("#ocr-official-form");
          const ocrOfficialImage = document.querySelector("#ocr-official-image");
          const ocrOfficialLanguage = document.querySelector("#ocr-official-language");
          const ocrOfficialButton = document.querySelector("#ocr-official-button");
          const ocrOfficialMessage = document.querySelector("#ocr-official-message");
          const ocrOfficialResults = document.querySelector("#ocr-official-results");
          const ocrDocumentPreview = document.querySelector("#ocr-document-preview");
          const ocrDocumentEmpty = document.querySelector("#ocr-document-empty");
          const ocrPageCount = document.querySelector("#ocr-page-count");
          const ocrAddDocument = document.querySelector("#ocr-add-document");
          const ocrDeleteImage = document.querySelector("#ocr-delete-image");
          const ocrResultsToggle = document.querySelector("#ocr-results-toggle");
          const ocrResultsContent = document.querySelector("#ocr-results-content");
          const ocrResultsEmpty = document.querySelector("#ocr-results-empty");
          const ocrQuickUploadForm = document.querySelector("#ocr-quick-upload-form");
          const ocrSessionSelect = document.querySelector("#ocr-session-select");
          const ocrImageFiles = document.querySelector("#ocr-image-files");
          const ocrUploadButton = document.querySelector("#ocr-upload-button");
          const ocrUploadMessage = document.querySelector("#ocr-upload-message");
          const ocrComparePanel =
            document.querySelector("#ocr-compare-panel");
          const ocrCompareForm =
            document.querySelector("#ocr-compare-form");
          const ocrReferenceImage =
            document.querySelector("#ocr-reference-image");
          const ocrComparisonImage =
            document.querySelector("#ocr-comparison-image");
          const ocrCompareLanguage =
            document.querySelector("#ocr-compare-language");
          const ocrCompareButton =
            document.querySelector("#ocr-compare-button");
          const ocrCompareMessage =
            document.querySelector("#ocr-compare-message");
          const ocrCompareResults =
            document.querySelector("#ocr-compare-results");
          const ocrCompareNote =
            document.querySelector("#ocr-compare-note");
          const ocrChangeList =
            document.querySelector("#ocr-change-list");
          const ocrReferenceText =
            document.querySelector("#ocr-reference-text");
          const ocrComparisonText =
            document.querySelector("#ocr-comparison-text");
          const selectedFilesMessage =
            document.querySelector("#selected-files");
          const moduleTitle = document.querySelector("#module-title");
          const moduleDescription =
            document.querySelector("#module-description");
          const modulePrivateBadge = document.querySelector("#module-private-badge");
          const ocrIntelligenceConfidence = document.querySelector("#ocr-intelligence-confidence");
          const ocrIntelligenceBar = document.querySelector("#ocr-intelligence-bar");
          const workspacePanel = document.querySelector("#workspace-panel");
          const referenceCard = document.querySelector(".reference-card");
          const collectionDescription = document.querySelector("#collection-description");
          const referenceWorkflowStep = document.querySelector(".reference-step");
          const workflowFinalTitle = document.querySelector("#workflow-final-title");
          const workflowFinalNote = document.querySelector("#workflow-final-note");
          const setupTitle = document.querySelector("#setup-title");
          const setupDescription = document.querySelector("#setup-description");
          const commandReferenceStep = document.querySelector("[data-command-reference-step]");
          const commandSelectLabel = document.querySelector("#command-select-label");
          const commandSelectNote = document.querySelector("#command-select-note");
          const commandActionLabel = document.querySelector("#command-action-label");
          const commandActionNote = document.querySelector("#command-action-note");
          const moduleProfiles = {
            manipulation: {
              title: "Manipulation Detection",
              description: "Analyze multiple images to detect potential manipulations and inconsistencies."
            },
            duplicates: {
              title: "Duplicate Detection",
              description: "Verify one uploaded image against the institution's private official image library."
            },
            ocr: {
              title: "OCR & Document Comparison",
              description: "Extract text from any image that contains it, review uncertain words, and compare image versions."
            }
          };
          let activeSessionImages = [];
          let activeModule = "manipulation";
          let activeOcrTask = "official";
          let confirmedReferenceImageId = null;
          const selectedComparisonImageIds = new Set();

          function updateOcrPreview(imageId) {
            // Each OCR task owns its uploaded files. The selected file is shown
            // in that task's dropdown instead of a separate preview/upload panel.
            return imageId;
          }

          async function showOcrTask(task, reloadImages = true) {
            activeOcrTask = task;
            if (reloadImages && activeModule === "ocr" && uploadSession.value) {
              await loadSessionImages(uploadSession.value, task);
              return;
            }
            for (const tab of document.querySelectorAll("[data-ocr-tab]")) {
              const selected = tab.dataset.ocrTab === task;
              tab.classList.toggle("is-active", selected);
              tab.setAttribute("aria-selected", String(selected));
            }
            for (const panel of document.querySelectorAll("[data-ocr-task]")) {
              panel.hidden = panel.dataset.ocrTask !== task;
            }
            const select = task === "official" ? ocrOfficialImage : task === "extract" ? ocrImage : ocrReferenceImage;
            const needsTwoDocuments = task === "compare";
            const canRun = needsTwoDocuments ? activeSessionImages.length >= 2 : activeSessionImages.length >= 1;
            const actionButton = task === "official" ? ocrOfficialButton : task === "extract" ? ocrButton : ocrCompareButton;
            actionButton.disabled = !canRun;
            actionButton.title = canRun ? "" : (needsTwoDocuments ? "Upload two documents to compare versions." : "Upload a document to begin.");
          }

          function openOcrResults() {
            ocrResultsContent.hidden = false;
            ocrResultsToggle.setAttribute("aria-expanded", "true");
            if (ocrResultsEmpty) ocrResultsEmpty.hidden = true;
          }

          for (const tab of document.querySelectorAll("[data-ocr-tab]")) {
            tab.addEventListener("click", () => { showOcrTask(tab.dataset.ocrTab); });
          }
          ocrResultsToggle.addEventListener("click", () => {
            const expanded = ocrResultsToggle.getAttribute("aria-expanded") === "true";
            ocrResultsContent.hidden = expanded;
            ocrResultsToggle.setAttribute("aria-expanded", String(!expanded));
          });

          function activateModule(moduleKey) {
            const profile = moduleProfiles[moduleKey];
            if (!profile) return;
            moduleTitle.textContent = profile.title;
            moduleDescription.textContent = profile.description;
            modulePrivateBadge.hidden = moduleKey !== "ocr";
            activeModule = moduleKey;
            document.body.dataset.activeModule = moduleKey;
            for (const view of document.querySelectorAll("[data-module-view]")) {
              view.hidden = view.dataset.moduleView !== moduleKey;
            }
            workspacePanel.hidden = moduleKey === "ocr";
            workspacePanel.dataset.module = moduleKey;
            if (referenceCard) referenceCard.hidden = moduleKey !== "manipulation";
            if (commandReferenceStep) commandReferenceStep.hidden = moduleKey !== "manipulation";
            if (commandSessionPanel) commandSessionPanel.hidden = moduleKey !== "manipulation";
            const collectionActionsMenu = document.querySelector(".collection-actions-menu");
            if (collectionActionsMenu) {
              collectionActionsMenu.open = moduleKey !== "manipulation";
              const summary = collectionActionsMenu.querySelector("summary");
              if (summary) summary.hidden = moduleKey !== "manipulation";
            }
            if (referenceWorkflowStep) referenceWorkflowStep.hidden = moduleKey !== "manipulation";
            for (const startButton of document.querySelectorAll("[data-start-module]")) {
              startButton.hidden = startButton.dataset.startModule !== moduleKey;
            }
            if (collectionDescription) {
              collectionDescription.textContent = moduleKey === "duplicates"
                ? "Select one submitted image to verify against private official records."
                : "Select one or more images to compare with your reference.";
            }
            if (findDuplicatesButton) {
              findDuplicatesButton.textContent = "Verify selected image";
            }
            if (commandSelectLabel) {
              commandSelectLabel.textContent = moduleKey === "duplicates" ? "Choose image" : "Select images";
            }
            if (commandSelectNote) {
              commandSelectNote.textContent = moduleKey === "duplicates"
                ? "Pick one submitted image"
                : "Choose images to review";
            }
            if (commandActionLabel) {
              commandActionLabel.textContent = moduleKey === "duplicates" ? "Verify" : "Analyse";
            }
            if (commandActionNote) {
              commandActionNote.textContent = moduleKey === "duplicates"
                ? "Check the official library"
                : "Run the selected check";
            }
            if (workflowFinalTitle) {
              workflowFinalTitle.textContent = moduleKey === "duplicates" ? "Verify" : "Compare";
            }
            if (workflowFinalNote) {
              workflowFinalNote.textContent = moduleKey === "duplicates"
                ? "Check official library"
                : "Select images to review";
            }
            if (setupTitle) {
              setupTitle.textContent = moduleKey === "duplicates"
                ? "Collection setup"
                : "Comparison setup";
            }
            if (setupDescription) {
              setupDescription.textContent = moduleKey === "duplicates"
                ? "Add a submitted image, then verify it against official records."
                : "Upload your images and choose a reference.";
            }
            comparisonPanel.hidden = true;
          }
          const initialModule = document.body.dataset.initialModule || "manipulation";
          activateModule(initialModule);

          function updateReferencePreview() {
            const selected = activeSessionImages.find(
              (image) => image.id === referenceImage.value
            );
            if (!selected) {
              referencePreview.hidden = true;
              referencePreview.removeAttribute("src");
              referencePreviewCaption.textContent =
                "Choose a session and upload images.";
              return;
            }

            referencePreview.src =
              `/api/images/${encodeURIComponent(selected.id)}/thumbnail`;
            referencePreview.alt = `Reference image: ${selected.original_name}`;
            referencePreview.hidden = false;
            referencePreviewCaption.textContent = selected.original_name;
          }

          function appendChangeRegions(container, regions) {
            const list = document.createElement("div");
            if (regions.length === 0) {
              const empty = document.createElement("p");
              empty.textContent =
                "No larger grouped areas were found. Small or scattered pixel changes may still be present.";
              list.appendChild(empty);
              container.appendChild(list);
              return;
            }

            for (let index = 0; index < regions.length; index += 1) {
              const region = regions[index];
              const card = document.createElement("article");
              card.className = "change-region";
              const title = document.createElement("strong");
              title.textContent = `Area ${index + 1}`;
              const location = document.createElement("p");
              location.textContent =
                `Starts around ${region.left_percent.toFixed(0)}% from the left and ` +
                `${region.top_percent.toFixed(0)}% from the top; about ` +
                `${region.width_percent.toFixed(0)}% of image width by ` +
                `${region.height_percent.toFixed(0)}% of image height.`;
              const area = document.createElement("p");
              area.textContent =
                `Changed pixels here: about ` +
                `${region.changed_pixel_percent.toFixed(2)}% of the whole checked image.`;
              card.append(title, location, area);
              list.appendChild(card);
            }
            container.appendChild(list);
          }

          function appendPairResult(container, result, referenceId, comparedId) {
            const regions = result.change_regions || [];
            const regionCount = result.change_region_count ?? regions.length;
            const overview = document.createElement("section");
            overview.className = "result-overview";
            const overviewTitle = document.createElement("h4");
            overviewTitle.textContent = "Quick read";
            const overviewText = document.createElement("p");
            overviewText.textContent = result.changed_pixel_percent === 0
              ? "No noticeable pixel changes were found in the area that could be compared."
              : `About ${result.changed_pixel_percent.toFixed(1)}% of the matched image area looks noticeably different, across ${regionCount} grouped area${regionCount === 1 ? "" : "s"}.`;

            const metrics = document.createElement("div");
            metrics.className = "result-metrics";
            const metricItems = [
              ["Pixels that look different", `${result.changed_pixel_percent.toFixed(1)}%`],
              ["Areas to review", String(regionCount)],
              ["Reference area compared", `${result.overlap_percent.toFixed(1)}%`]
            ];
            for (const [label, value] of metricItems) {
              const metric = document.createElement("div");
              metric.className = "result-metric";
              const metricLabel = document.createElement("span");
              metricLabel.textContent = label;
              const metricValue = document.createElement("strong");
              metricValue.textContent = value;
              metric.append(metricLabel, metricValue);
              metrics.appendChild(metric);
            }

            const caveat = document.createElement("p");
            caveat.className = "result-caveat";
            caveat.textContent =
              "These are visual clues for review. They cannot explain why the images differ or prove that either image was manipulated. " +
              describeAlignment(result);
            overview.append(overviewTitle, overviewText, metrics, caveat);
            container.appendChild(overview);

            const visuals = document.createElement("div");
            visuals.className = "comparison-visuals";
            const visualItems = [
              {
                title: "Reference image (the one you chose)",
                src: `/api/images/${encodeURIComponent(referenceId)}/thumbnail`,
                alt: `Reference image ${result.reference_image}`
              },
              {
                title: "Image being checked",
                src: `/api/images/${encodeURIComponent(comparedId)}/thumbnail`,
                alt: `Image being checked: ${result.comparison_image}`
              },
              {
                title: "Difference map (brightened to show detail)",
                src: `/api/comparisons/${encodeURIComponent(result.comparison_id)}/difference`,
                alt: `Brightened pixel difference map for ${result.comparison_image}`
              },
              {
                title: "Changes highlighted in red",
                src: `/api/comparisons/${encodeURIComponent(result.comparison_id)}/overlay`,
                alt: `Red overlay of visible differences in ${result.comparison_image}`
              }
            ];
            for (const item of visualItems) {
              const figure = document.createElement("figure");
              const caption = document.createElement("figcaption");
              caption.textContent = item.title;
              const image = document.createElement("img");
              image.src = item.src;
              image.alt = item.alt;
              image.loading = "lazy";
              figure.append(caption, image);
              visuals.appendChild(figure);
            }
            container.appendChild(visuals);

            const regionDetails = document.createElement("details");
            regionDetails.className = "result-details";
            const regionSummary = document.createElement("summary");
            regionSummary.textContent = `Where are the changes? (${regionCount} area${regionCount === 1 ? "" : "s"})`;
            const regionContainer = document.createElement("div");
            regionContainer.className = "result-details-content change-region-results";
            const regionExplanation = document.createElement("p");
            regionExplanation.textContent =
              "These are approximate locations of groups of changed pixels. Tiny or scattered changes may not be listed.";
            appendChangeRegions(regionContainer, regions);
            regionContainer.prepend(regionExplanation);
            regionDetails.append(regionSummary, regionContainer);

            const checks = document.createElement("section");
            renderForensicChecks(checks, result.file_checks || []);
            container.append(regionDetails, checks);
            appendObjectChangeResult(
              container,
              result.object_change_analysis || {}
            );
            appendMachineLearningResult(
              container,
              result.ml_analysis || {},
              result,
              referenceId,
              comparedId
            );
          }

          function appendObjectChangeResult(container, analysis) {
            const section = document.createElement("section");
            section.className = "object-change-result";
            const heading = document.createElement("h3");
            heading.textContent = analysis.status === "available"
              ? "Possible added or missing objects"
              : "Object check unavailable";
            const message = document.createElement("p");
            message.className = analysis.status === "available"
              ? "object-change-caveat"
              : "object-change-status";
            message.textContent = analysis.message ||
              "The object check could not return a result for these photos.";
            section.append(heading, message);

            if (analysis.status === "available") {
              const scope = document.createElement("p");
              scope.className = "object-change-scope";
              scope.textContent =
                "This check recognizes common object types only. It compares the two photos, but may be confused by camera angle, cropping, lighting, or objects hidden from view.";
              section.appendChild(scope);

              const findings = Array.isArray(analysis.findings) ? analysis.findings : [];
              if (findings.length) {
                const list = document.createElement("ul");
                list.className = "object-change-findings";
                for (const finding of findings) {
                  const item = document.createElement("li");
                  const objectName = String(finding.object || "object");
                  item.textContent = finding.kind === "possibly_missing"
                    ? `${objectName}: seen in the reference photo, not spotted in the photo being checked.`
                    : `${objectName}: spotted in the photo being checked, not in the reference.`;
                  if (Number.isFinite(Number(finding.left_percent)) &&
                      Number.isFinite(Number(finding.top_percent))) {
                    const location = document.createElement("span");
                    const photoLabel = finding.image_side === "reference"
                      ? "reference photo"
                      : "photo being checked";
                    location.textContent =
                      `Approximate location in the ${photoLabel}: ` +
                      `${Number(finding.left_percent).toFixed(0)}% from the left, ` +
                      `${Number(finding.top_percent).toFixed(0)}% from the top.`;
                    item.appendChild(location);
                  }
                  list.appendChild(item);
                }
                section.appendChild(list);
              }
            }
            container.appendChild(section);
          }

          function appendMachineLearningResult(container, analysis, result, referenceId, comparedId) {
            const section = document.createElement("section");
            section.className = "ml-review-result";
            if (analysis.quality_status === "experimental") {
              section.classList.add("ml-review-experimental");
            }
            const heading = document.createElement("h3");
            heading.textContent = analysis.status === "available"
              ? "AI image review (experimental)"
              : analysis.status === "not_validated"
                ? "AI review is turned off"
                : analysis.status === "not_trained"
                  ? "AI review is unavailable"
                  : "AI review could not run";
            const explanation = document.createElement("p");
            explanation.className = analysis.status === "available"
              ? "ml-review-warning"
              : "ml-review-status";
            if (analysis.status === "available") {
              explanation.textContent =
                "This tool is still being tested. In our tests, it often marked normal parts of images by mistake, and it can miss real edits. Red marks are only suggestions to look closer—not proof that anything was changed.";
            } else if (analysis.status === "not_validated") {
              explanation.textContent =
                "The saved checkpoint is not approved for review. Use the project's experimental v4 checkpoint or a model with independent external validation.";
            } else if (analysis.status === "not_trained") {
              explanation.textContent =
                "The trained model file is missing, so no model result is available. The regular image comparison is still shown.";
            } else {
              explanation.textContent =
                "The model could not review this image. The regular image comparison is still shown.";
            }
            section.append(heading, explanation);

            if (analysis.status === "available") {
              const summary = document.createElement("div");
              summary.className = "ml-review-summary";
              const markedPercent = Math.min(
                100,
                Math.max(0, Number(analysis.flagged_pixel_percent) || 0)
              );
              const metricLabel = document.createElement("span");
              metricLabel.textContent = "What the AI marked";
              const metricValue = document.createElement("strong");
              metricValue.textContent = `${markedPercent.toFixed(1)}%`;
              const meter = document.createElement("progress");
              meter.max = 100;
              meter.value = markedPercent;
              meter.setAttribute("aria-label", "Share of image highlighted by the model");
              const metricNote = document.createElement("span");
              metricNote.textContent =
                `${markedPercent < 1 ? "Only a tiny area" : markedPercent < 5 ? "A small area" : markedPercent < 20 ? "A noticeable area" : "A large area"} is colored red. This is not the percent edited or the chance of an edit.`;
              summary.append(metricLabel, metricValue, meter, metricNote);

              const threshold = Number(analysis.threshold);
              const thresholdLabel = Number.isFinite(threshold)
                ? threshold.toFixed(2)
                : "not recorded";
              const technicalDetails = document.createElement("details");
              technicalDetails.className = "ml-review-technical";
              const technicalSummary = document.createElement("summary");
              technicalSummary.textContent = "Technical details";
              const technicalText = document.createElement("p");
              technicalText.textContent =
                `Checkpoint: ${analysis.model_version || analysis.model_name || "unknown"} · ` +
                `Highlight threshold: ${thresholdLabel} · ` +
                `Device: ${analysis.processing_device || "unknown"}` +
                (analysis.inference_resolution
                  ? ` · U-Net input: ${analysis.inference_resolution.width} × ${analysis.inference_resolution.height}`
                  : "") +
                ". On CPU, large images may be downsampled for model inference; the heatmap is resized for display.";
              technicalDetails.append(technicalSummary, technicalText);

              const scope = document.createElement("p");
              scope.className = "ml-review-scope";
              scope.textContent =
                "The AI checks only the image being reviewed. Use the reference image to compare them yourself; the AI does not compare the two images.";

              const sourcePair = document.createElement("div");
              sourcePair.className = "ml-review-source-pair";
              for (const item of [
                {
                  title: "Reference (chosen image)",
                  source: `/api/images/${encodeURIComponent(referenceId)}/thumbnail`,
                  alt: `Reference image ${result.reference_image || ""}`
                },
                {
                  title: "Image being reviewed",
                  source: `/api/images/${encodeURIComponent(comparedId)}/thumbnail`,
                  alt: `Compared image ${result.comparison_image || ""}`
                }
              ]) {
                const figure = document.createElement("figure");
                const caption = document.createElement("figcaption");
                caption.textContent = item.title;
                const image = document.createElement("img");
                image.src = item.source;
                image.alt = item.alt;
                image.loading = "lazy";
                figure.append(caption, image);
                sourcePair.appendChild(figure);
              }

              const controls = document.createElement("div");
              controls.className = "ml-review-controls";
              const overlayButton = document.createElement("button");
              overlayButton.type = "button";
              overlayButton.className = "button-link ml-review-view-button";
              overlayButton.textContent = "Highlighted view";
              overlayButton.setAttribute("aria-pressed", "true");
              const heatmapButton = document.createElement("button");
              heatmapButton.type = "button";
              heatmapButton.className = "button-link ml-review-view-button";
              heatmapButton.textContent = "Gray map";
              heatmapButton.setAttribute("aria-pressed", "false");
              controls.append(overlayButton, heatmapButton);

              const opacityControl = document.createElement("label");
              opacityControl.className = "ml-review-slider";
              const opacityTitle = document.createElement("span");
              opacityTitle.textContent = "Highlight strength";
              const opacitySlider = document.createElement("input");
              opacitySlider.type = "range";
              opacitySlider.min = "0";
              opacitySlider.max = "100";
              opacitySlider.step = "5";
              opacitySlider.value = "100";
              opacitySlider.setAttribute("aria-label", "Highlight strength");
              const opacityValue = document.createElement("output");
              opacityValue.textContent = "100%";
              opacityControl.append(opacityTitle, opacitySlider, opacityValue);
              controls.appendChild(opacityControl);

              const zoomControl = document.createElement("label");
              zoomControl.className = "ml-review-slider";
              const zoomTitle = document.createElement("span");
              zoomTitle.textContent = "Zoom in";
              const zoomSlider = document.createElement("input");
              zoomSlider.type = "range";
              zoomSlider.min = "100";
              zoomSlider.max = "300";
              zoomSlider.step = "25";
              zoomSlider.value = "100";
              zoomSlider.setAttribute("aria-label", "Model result zoom");
              const zoomValue = document.createElement("output");
              zoomValue.textContent = "100%";
              zoomControl.append(zoomTitle, zoomSlider, zoomValue);
              controls.appendChild(zoomControl);

              const stage = document.createElement("div");
              stage.className = "ml-review-stage";
              const stageContent = document.createElement("div");
              stageContent.className = "ml-review-stage-content";
              const baseImage = document.createElement("img");
              baseImage.src = `/api/images/${encodeURIComponent(comparedId)}/thumbnail`;
              baseImage.alt = "";
              baseImage.className = "ml-review-stage-image";
              const overlayImage = document.createElement("img");
              overlayImage.src = analysis.overlay_url;
              overlayImage.alt = "Model overlay on the compared image";
              overlayImage.className = "ml-review-stage-image";
              const heatmapImage = document.createElement("img");
              heatmapImage.src = analysis.heatmap_url;
              heatmapImage.alt = "Score map. Brighter areas show where the model responded more strongly.";
              heatmapImage.className = "ml-review-stage-image";
              heatmapImage.hidden = true;
              stageContent.append(baseImage, overlayImage, heatmapImage);
              stage.appendChild(stageContent);

              let activeView = "overlay";
              const setView = (view) => {
                activeView = view;
                const showingHeatmap = view === "heatmap";
                baseImage.hidden = showingHeatmap;
                overlayImage.hidden = showingHeatmap;
                heatmapImage.hidden = !showingHeatmap;
                opacityControl.hidden = showingHeatmap;
                overlayButton.setAttribute("aria-pressed", String(!showingHeatmap));
                heatmapButton.setAttribute("aria-pressed", String(showingHeatmap));
              };
              overlayButton.addEventListener("click", () => setView("overlay"));
              heatmapButton.addEventListener("click", () => setView("heatmap"));
              opacitySlider.addEventListener("input", () => {
                const opacity = Number(opacitySlider.value);
                overlayImage.style.opacity = String(opacity / 100);
                opacityValue.textContent = `${opacity}%`;
              });
              zoomSlider.addEventListener("input", () => {
                const zoom = Number(zoomSlider.value);
                stageContent.style.transform = `scale(${zoom / 100})`;
                zoomValue.textContent = `${zoom}%`;
              });

              const legend = document.createElement("div");
              legend.className = "ml-review-heatmap-legend";
              const legendNote = document.createElement("span");
              legendNote.textContent =
                "Brighter areas caught the AI's attention. They are not confirmed edits.";
              const legendScale = document.createElement("div");
              legendScale.className = "ml-review-heatmap-scale";
              const lowerScore = document.createElement("span");
              lowerScore.textContent = "Less";
              const legendBar = document.createElement("span");
              legendBar.className = "ml-review-heatmap-gradient";
              const higherScore = document.createElement("span");
              higherScore.textContent = "More";
              legendScale.append(lowerScore, legendBar, higherScore);
              legend.append(legendNote, legendScale);
              legend.hidden = true;
              heatmapButton.addEventListener("click", () => {
                legend.hidden = false;
              });
              overlayButton.addEventListener("click", () => {
                legend.hidden = true;
              });

              const downloadButton = document.createElement("button");
              downloadButton.type = "button";
              downloadButton.className = "button-link ml-review-download";
              downloadButton.textContent = "Download review image";
              const downloadStatus = document.createElement("p");
              downloadStatus.className = "ml-review-download-status";
              downloadStatus.setAttribute("role", "status");
              downloadStatus.setAttribute("aria-live", "polite");
              downloadButton.addEventListener("click", async () => {
                downloadButton.disabled = true;
                downloadStatus.textContent = "Preparing your review image…";
                const loadImage = (source) => new Promise((resolve, reject) => {
                  const image = new Image();
                  image.onload = () => resolve(image);
                  image.onerror = () => reject(new Error("A review image could not be loaded for download."));
                  image.src = source;
                });
                try {
                  const [reference, compared, modelView] = await Promise.all([
                    loadImage(`/api/images/${encodeURIComponent(referenceId)}/thumbnail`),
                    loadImage(`/api/images/${encodeURIComponent(comparedId)}/thumbnail`),
                    loadImage(activeView === "heatmap" ? analysis.heatmap_url : analysis.overlay_url)
                  ]);
                  const panelWidth = 720;
                  const maxImageHeight = 900;
                  const padding = 28;
                  const gap = 20;
                  const titleHeight = 32;
                  const fit = (image) => {
                    const scale = Math.min(
                      panelWidth / image.naturalWidth,
                      maxImageHeight / image.naturalHeight,
                      1
                    );
                    return {
                      width: image.naturalWidth * scale,
                      height: image.naturalHeight * scale
                    };
                  };
                  const images = [reference, compared, modelView];
                  const sizes = images.map(fit);
                  const imageAreaHeight = Math.max(...sizes.map((size) => size.height));
                  const canvas = document.createElement("canvas");
                  canvas.width = padding * 2 + panelWidth * 3 + gap * 2;
                  canvas.height = padding * 2 + titleHeight + imageAreaHeight + 70;
                  const context = canvas.getContext("2d");
                  if (!context) {
                    throw new Error("Could not create the comparison download.");
                  }
                  context.fillStyle = "#ffffff";
                  context.fillRect(0, 0, canvas.width, canvas.height);
                  context.font = "bold 18px Arial";
                  context.fillStyle = "#243b5a";
                  const titles = [
                    "Reference image",
                    "Image being reviewed",
                    activeView === "heatmap" ? "Score map" : "Highlighted view"
                  ];
                  images.forEach((image, index) => {
                    const x = padding + index * (panelWidth + gap);
                    context.fillText(titles[index], x, padding + 20);
                    const size = sizes[index];
                    const y = padding + titleHeight + (imageAreaHeight - size.height) / 2;
                    if (index === 2 && activeView === "overlay") {
                      context.drawImage(compared, x, y, size.width, size.height);
                      context.globalAlpha = Number(opacitySlider.value) / 100;
                      context.drawImage(image, x, y, size.width, size.height);
                      context.globalAlpha = 1;
                    } else {
                      context.drawImage(image, x, y, size.width, size.height);
                    }
                  });
                  context.font = "14px Arial";
                  context.fillStyle = "#526781";
                  context.fillText(
                    `Marked for review: ${Number(analysis.flagged_pixel_percent).toFixed(1)}% · ` +
                    `Experimental model output · Not a verdict.`,
                    padding,
                    canvas.height - padding
                  );
                  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
                  if (!blob) {
                    throw new Error("The comparison image could not be encoded.");
                  }
                  const downloadUrl = URL.createObjectURL(blob);
                  const link = document.createElement("a");
                  const safeName = String(result.comparison_image || "image")
                    .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "_");
                  link.href = downloadUrl;
                  link.download = `${safeName}_model-review.png`;
                  document.body.appendChild(link);
                  link.click();
                  link.remove();
                  window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
                  downloadStatus.textContent = "Review image downloaded.";
                } catch (error) {
                  downloadStatus.textContent = error.message || "Could not download the comparison review.";
                } finally {
                  downloadButton.disabled = false;
                }
              });

              section.append(
                summary,
                technicalDetails,
                scope,
                sourcePair,
                controls,
                stage,
                legend,
                downloadButton,
                downloadStatus
              );
            } else {
              section.classList.add("ml-review-unavailable");
            }
            container.appendChild(section);
          }

          function updateComparisonSelectionUI() {
            const count = selectedComparisonImageIds.size;
            if (activeModule === "duplicates") {
              selectedComparisonCount.textContent = count === 1
                ? "One image selected for verification."
                : "Select one image for verification.";
              findDuplicatesButton.disabled = count !== 1;
              for (const checkbox of uploadedImages.querySelectorAll("input[data-compare-image-id]")) {
                checkbox.checked = selectedComparisonImageIds.has(checkbox.dataset.compareImageId);
                checkbox.disabled = false;
              }
              return;
            }
            selectedComparisonCount.textContent = count
              ? `${count} image${count === 1 ? "" : "s"} selected for comparison.`
              : "No images selected for comparison.";
            compareSelectedButton.disabled =
              !confirmedReferenceImageId || count === 0 || compareSelectedButton.dataset.running === "true";
            for (const checkbox of uploadedImages.querySelectorAll("input[data-compare-image-id]")) {
              const imageId = checkbox.dataset.compareImageId;
              checkbox.checked = selectedComparisonImageIds.has(imageId);
              checkbox.disabled = imageId === confirmedReferenceImageId;
              const card = checkbox.closest(".image-result");
              card?.classList.toggle("is-selected", checkbox.checked);
              card?.classList.toggle("is-reference", imageId === referenceImage.value);
              card?.classList.toggle(
                "is-confirmed-reference",
                imageId === confirmedReferenceImageId
              );
            }
          }

          function resetReferenceConfirmation() {
            confirmedReferenceImageId = null;
            referenceConfirmationMessage.textContent =
              "Confirm the selected reference image before comparing.";
            confirmReferenceButton.textContent = "Confirm reference image";
            updateComparisonSelectionUI();
          }

          function showConfirmedReference() {
            const selected = activeSessionImages.find(
              (image) => image.id === confirmedReferenceImageId
            );
            if (!selected) {
              referenceConfirmationMessage.textContent = "Choose an image first.";
              return;
            }
            selectedComparisonImageIds.delete(confirmedReferenceImageId);
            referenceConfirmationMessage.textContent =
              `Confirmed reference image: ${selected.original_name}. Now select comparison images in the collection.`;
            confirmReferenceButton.textContent = "Reference confirmed";
            updateComparisonSelectionUI();
          }

          async function compareSelectedImages() {
            batchComparisonResults.replaceChildren();
            comparisonSummary.hidden = true;
            comparisonPanel.hidden = false;
            comparisonEmptyState.hidden = true;
            comparisonMessage.textContent = "";
            if (!uploadSession.value || !confirmedReferenceImageId) {
              comparisonMessage.textContent =
                "Select and confirm a reference image first.";
              return;
            }
            const sessionId = uploadSession.value;
            const referenceId = confirmedReferenceImageId;
            const targets = activeSessionImages.filter(
              (image) => selectedComparisonImageIds.has(image.id) &&
                image.id !== referenceId
            );
            if (targets.length === 0) {
              comparisonMessage.textContent =
                "Select at least one different image in the collection.";
              return;
            }

            compareSelectedButton.dataset.running = "true";
            compareSelectedButton.disabled = true;
            compareSelectedButton.textContent = `Comparing ${targets.length} image${targets.length === 1 ? "" : "s"}...`;
            const resultCards = targets.map((image, index) => {
              const card = document.createElement("details");
              card.className = "batch-comparison-card compact-result-card";
              if (index === 0) card.open = true;

              const summary = document.createElement("summary");
              summary.className = "batch-result-summary";
              const thumbnails = document.createElement("span");
              thumbnails.className = "batch-result-thumbnails";
              const referenceThumb = document.createElement("img");
              referenceThumb.src = `/api/images/${encodeURIComponent(referenceId)}/thumbnail`;
              referenceThumb.alt = "";
              referenceThumb.loading = "lazy";
              const comparedThumb = document.createElement("img");
              comparedThumb.src = `/api/images/${encodeURIComponent(image.id)}/thumbnail`;
              comparedThumb.alt = "";
              comparedThumb.loading = "lazy";
              const versus = document.createElement("span");
              versus.className = "batch-result-versus";
              versus.textContent = "vs";
              thumbnails.append(referenceThumb, versus, comparedThumb);

              const summaryText = document.createElement("span");
              summaryText.className = "batch-result-text";
              const title = document.createElement("strong");
              title.textContent = image.original_name;
              const status = document.createElement("span");
              status.className = "batch-result-status";
              status.textContent = "Preparing comparison…";
              summaryText.append(title, status);
              summary.append(thumbnails, summaryText);

              const detailContent = document.createElement("div");
              detailContent.className = "batch-result-details";
              card.append(summary, detailContent);
              batchComparisonResults.appendChild(card);
              return { image, card, status, detailContent };
            });

            try {
              const settled = [];
              for (const [index, { image, card, status, detailContent }] of resultCards.entries()) {
                compareSelectedButton.textContent =
                  `Comparing ${index + 1} of ${targets.length}...`;
                status.textContent = `Processing ${index + 1} of ${targets.length}...`;
                try {
                  const response = await fetch(
                    `/api/sessions/${encodeURIComponent(sessionId)}/compare`,
                    {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify({
                        reference_image_id: referenceId,
                        comparison_image_id: image.id
                      })
                    }
                  );
                  const result = await response.json();
                  if (!response.ok) {
                    throw new Error(result.detail || `Could not compare ${image.original_name}.`);
                  }
                  const areaCount = result.change_region_count ?? (result.change_regions || []).length;
                  status.textContent = result.changed_pixel_percent === 0
                    ? "No noticeable pixel changes found"
                    : `${result.changed_pixel_percent.toFixed(1)}% visibly different · ${areaCount} area${areaCount === 1 ? "" : "s"} to review`;
                  status.classList.add("complete");
                  appendPairResult(detailContent, result, referenceId, image.id);
                  if (index === 0) card.open = true;
                  settled.push({ status: "fulfilled", value: result });
                } catch (reason) {
                  settled.push({ status: "rejected", reason });
                }
              }

              const failures = settled.filter((item) => item.status === "rejected");
              const completedResults = settled
                .filter((item) => item.status === "fulfilled")
                .map((item) => item.value);
              if (completedResults.length) {
                const changedCount = completedResults.filter(
                  (item) => Number(item.changed_pixel_percent) > 0
                ).length;
                const averageDifference = completedResults.reduce(
                  (total, item) => total + Number(item.changed_pixel_percent || 0), 0
                ) / completedResults.length;
                comparisonSummaryTitle.textContent = changedCount
                  ? `${changedCount} image${changedCount === 1 ? "" : "s"} have visible changes to review`
                  : "No noticeable pixel changes found";
                comparisonSummaryCount.textContent =
                  `${completedResults.length} of ${targets.length}`;
                comparisonSummaryNote.textContent =
                  `Average visible pixel difference: ${averageDifference.toFixed(1)}%. ` +
                  "This describes visual differences only; it does not establish why the files differ.";
                comparisonSummary.hidden = false;
              }
              comparisonMessage.textContent = failures.length
                ? `Compared ${targets.length - failures.length} of ${targets.length} images. Open a row to review its details; ${failures.length} could not be completed.`
                : `Compared ${targets.length} image${targets.length === 1 ? "" : "s"}. Open any row to review the difference map and checks.`;
              settled.forEach((item, index) => {
                if (item.status === "rejected") {
                  resultCards[index].status.textContent = "Comparison could not be completed";
                  resultCards[index].status.classList.add("error");
                  const error = document.createElement("p");
                  error.setAttribute("role", "alert");
                  error.textContent = item.reason?.message || "This comparison could not be completed.";
                  resultCards[index].detailContent.appendChild(error);
                }
              });
            } catch (error) {
              comparisonMessage.textContent = error.message || "The comparisons could not be completed.";
            } finally {
              compareSelectedButton.dataset.running = "false";
              compareSelectedButton.textContent = "Run analysis";
              updateComparisonSelectionUI();
            }
          }

          function renderForensicChecks(container, checks) {
            container.replaceChildren();
            container.className = "file-visual-checks";

            const heading = document.createElement("h3");
            heading.textContent = "File & visual checks";
            const intro = document.createElement("p");
            intro.className = "checks-intro";
            intro.textContent = "A quick summary of signals found while comparing these images.";

            const counts = {
              difference: checks.filter((check) => check.status === "difference").length,
              same: checks.filter((check) => check.status === "same").length,
              unavailable: checks.filter((check) => check.status === "unavailable").length,
              review: checks.filter((check) => check.status === "review").length
            };
            const summary = document.createElement("div");
            summary.className = "check-summary";
            const summaryItems = [
              ["difference", "Differences"],
              ["same", "Match"],
              ["unavailable", "Not present"],
              ["review", "Review"]
            ];
            for (const [status, label] of summaryItems) {
              const item = document.createElement("div");
              item.className = `check-summary-item ${status}`;
              const value = document.createElement("strong");
              value.textContent = String(counts[status]);
              const name = document.createElement("span");
              name.textContent = label;
              item.append(value, name);
              summary.appendChild(item);
            }

            const visualCheckNames = new Set([
              "Noise and sharpness consistency",
              "Repeated or copied patterns",
              "Edges, lighting, shadows, and perspective"
            ]);
            const groups = [
              {
                title: "File properties",
                items: checks.filter((check) => !visualCheckNames.has(check.name))
              },
              {
                title: "Visual clues",
                items: checks.filter((check) => visualCheckNames.has(check.name))
              }
            ];

            const content = document.createElement("div");
            content.className = "check-groups";
            const statusLabels = {
              difference: "Different",
              same: "Same",
              unavailable: "Not present",
              review: "Review"
            };
            for (const group of groups) {
              if (group.items.length === 0) continue;
              const section = document.createElement("section");
              section.className = "check-group";
              const groupHeading = document.createElement("h4");
              groupHeading.textContent = group.title;
              const list = document.createElement("div");
              list.className = "check-list";
              for (const check of group.items) {
                const row = document.createElement("article");
                row.className = `check-row ${check.status}`;
                const name = document.createElement("strong");
                name.textContent = check.name;
                const status = document.createElement("span");
                status.className = `check-status ${check.status}`;
                status.textContent = check.status === "unavailable" && !check.detail.toLowerCase().startsWith("neither")
                  ? "Unavailable"
                  : statusLabels[check.status] || "Review";
                const detail = document.createElement("p");
                detail.textContent = check.detail;
                row.append(name, status, detail);
                list.appendChild(row);
              }
              section.append(groupHeading, list);
              content.appendChild(section);
            }

            const caveat = document.createElement("p");
            caveat.className = "checks-caveat";
            caveat.textContent = "Differences are clues for review, not proof of manipulation.";
            container.append(heading, intro, summary, content, caveat);
          }

          async function loadSessions() {
            const response = await fetch(
              `/api/sessions?module_key=${encodeURIComponent(activeModule)}`
            );

            if (!response.ok) {
              throw new Error("Could not load sessions.");
            }

            const sessions = await response.json();
            const previousSelection = uploadSession.value;
            const previousOcrSelection = ocrSessionSelect.value;

            sessionList.replaceChildren();
            uploadSession.replaceChildren();
            ocrSessionSelect.replaceChildren();

            const placeholder = document.createElement("option");
            placeholder.value = "";
            placeholder.textContent = "Select a session";
            uploadSession.appendChild(placeholder);
            ocrSessionSelect.appendChild(placeholder.cloneNode(true));

            for (const session of sessions) {
              const option = document.createElement("option");
              option.value = session.id;
              option.textContent = session.name;
              uploadSession.appendChild(option);
              ocrSessionSelect.appendChild(option.cloneNode(true));

              const card = document.createElement("article");
              card.className = "session-card";

              const title = document.createElement("h3");
              title.textContent = session.name;

              const date = document.createElement("p");
              date.textContent =
                "Created " + new Date(session.created_at).toLocaleString();

              const header = document.createElement("div");
              header.className = "session-card-header";
              const text = document.createElement("div");
              text.append(title, date);
              const deleteButton = document.createElement("button");
              deleteButton.type = "button";
              deleteButton.className = "delete-button";
              deleteButton.textContent = "Delete session";
              deleteButton.addEventListener("click", async () => {
                const confirmed = window.confirm(
                  `Delete the session “${session.name}” and all its uploaded images? This cannot be undone.`
                );
                if (!confirmed) return;
                deleteButton.disabled = true;
                try {
                  const deletion = await fetch(
                    `/api/sessions/${encodeURIComponent(session.id)}`,
                    { method: "DELETE" }
                  );
                  const result = await deletion.json();
                  if (!deletion.ok) throw new Error(result.detail || "Could not delete the session.");
                  if (uploadSession.value === session.id) {
                    uploadSession.value = "";
                    await loadSessionImages("");
                  }
                  await loadSessions();
                } catch (error) {
                  message.textContent = error.message;
                  deleteButton.disabled = false;
                }
              });
              header.append(text, deleteButton);
              card.appendChild(header);
              sessionList.appendChild(card);
            }

            if (sessions.length === 0) {
              const emptyMessage = document.createElement("p");
              emptyMessage.textContent = "No sessions yet.";
              sessionList.appendChild(emptyMessage);
            }

            if (sessions.some((session) => session.id === previousSelection)) {
              uploadSession.value = previousSelection;
            }
            if (sessions.some((session) => session.id === previousOcrSelection)) {
              ocrSessionSelect.value = previousOcrSelection;
            } else {
              ocrSessionSelect.value = uploadSession.value;
            }
            if (deleteActiveSessionButton) {
              deleteActiveSessionButton.disabled = !uploadSession.value;
            }
          }

          async function loadSessionImages(sessionId, ocrTask = null) {
            uploadedImages.replaceChildren();
            batchComparisonResults.replaceChildren();
            comparisonSummary.hidden = true;
            comparisonEmptyState.hidden = false;
            duplicatePanel.hidden = true;
            duplicateResults.replaceChildren();
            duplicateMessage.textContent = "";
            comparisonPanel.hidden = true;
            comparisonMessage.textContent = "";
            selectedComparisonImageIds.clear();
            confirmedReferenceImageId = null;
            confirmReferenceButton.textContent = "Confirm reference image";
            referenceConfirmationMessage.textContent =
              "Choose a reference image, then confirm it before comparing.";
            confirmReferenceButton.disabled = true;
            compareSelectedButton.dataset.running = "false";
            compareSelectedButton.textContent = "Run analysis";
            ocrPanel.hidden = true;
            ocrResults.hidden = true;
            ocrMessage.textContent = "";
            ocrOfficialPanel.hidden = true;
            ocrOfficialResults.hidden = true;
            ocrOfficialResults.replaceChildren();
            ocrOfficialMessage.textContent = "";
            ocrComparePanel.hidden = true;
            ocrCompareResults.hidden = true;
            ocrCompareMessage.textContent = "";

            if (!sessionId) {
              activeSessionImages = [];
              deleteCollectionButton.disabled = true;
              referenceImage.replaceChildren();
              updateReferencePreview();
              updateComparisonSelectionUI();
              showOcrTask(activeOcrTask);
              return;
            }

            const ocrFilter = activeModule === "ocr"
              ? `?ocr_task=${encodeURIComponent(ocrTask || activeOcrTask)}`
              : "";
            const response = await fetch(
              `/api/sessions/${encodeURIComponent(sessionId)}/images${ocrFilter}`
            );
            const images = await response.json();

            if (!response.ok) {
              throw new Error(
                images.detail || "Could not load image details."
              );
            }

            activeSessionImages = images;
            deleteCollectionButton.disabled = images.length === 0;

            const previousOCRImage = ocrImage.value;
            const previousOfficialOCRImage = ocrOfficialImage.value;
            ocrImage.replaceChildren();
            ocrOfficialImage.replaceChildren();
            for (const image of images) {
              const option = document.createElement("option");
              option.value = image.id;
              option.textContent = image.original_name;
              ocrImage.appendChild(option);
              ocrOfficialImage.appendChild(option.cloneNode(true));
            }
            ocrPanel.hidden = images.length === 0;
            ocrOfficialPanel.hidden = images.length === 0;
            if (images.some((image) => image.id === previousOCRImage)) {
              ocrImage.value = previousOCRImage;
            }
            if (images.some((image) => image.id === previousOfficialOCRImage)) {
              ocrOfficialImage.value = previousOfficialOCRImage;
            }

            const previousOCRReference = ocrReferenceImage.value;
            const previousOCRComparison = ocrComparisonImage.value;
            for (const select of [ocrReferenceImage, ocrComparisonImage]) {
              select.replaceChildren();
              for (const image of images) {
                const option = document.createElement("option");
                option.value = image.id;
                option.textContent = image.original_name;
                select.appendChild(option);
              }
            }
            ocrComparePanel.hidden = images.length < 2;
            if (images.some((image) => image.id === previousOCRReference)) {
              ocrReferenceImage.value = previousOCRReference;
            }
            if (images.some((image) => image.id === previousOCRComparison)) {
              ocrComparisonImage.value = previousOCRComparison;
            } else if (images.length >= 2) {
              ocrComparisonImage.value = images[1].id;
            }
            await showOcrTask(activeOcrTask, false);

            referenceImage.replaceChildren();
            for (const image of images) {
              const option = document.createElement("option");
              option.value = image.id;
              option.textContent = image.original_name;
              referenceImage.appendChild(option);
            }

            comparisonPanel.hidden = true;
            confirmReferenceButton.disabled = images.length === 0;
            if (images.length > 0) {
              referenceImage.value = images[0].id;
            }
            updateReferencePreview();

            for (const image of images) {
              const card = document.createElement("article");
              card.className = "image-result";
              card.dataset.imageId = image.id;

              const thumbnail = document.createElement("img");
              thumbnail.src = `/api/images/${encodeURIComponent(image.id)}/thumbnail`;
              thumbnail.alt = `Preview of ${image.original_name}`;
              thumbnail.loading = "lazy";

              const title = document.createElement("h3");
              title.textContent = image.original_name;

              const details = document.createElement("p");
              details.textContent =
                `${image.width} x ${image.height} | ${image.image_format} | ` +
                `${(image.size_bytes / 1024).toFixed(1)} KB`;

              const hash = document.createElement("p");
              hash.textContent = `SHA-256: ${image.sha256}`;
              const technicalDetails = document.createElement("details");
              technicalDetails.className = "image-technical-details";
              const technicalSummary = document.createElement("summary");
              technicalSummary.textContent = "Image details";
              technicalDetails.append(technicalSummary, details, hash);

              const compareChoice = document.createElement("label");
              compareChoice.className = "comparison-choice";
              const checkbox = document.createElement("input");
              checkbox.type = "checkbox";
              checkbox.dataset.compareImageId = image.id;
              checkbox.checked = selectedComparisonImageIds.has(image.id);
              checkbox.disabled = activeModule === "manipulation" && image.id === confirmedReferenceImageId;
              checkbox.addEventListener("change", () => {
                if (checkbox.checked) {
                  if (activeModule === "duplicates") {
                    selectedComparisonImageIds.clear();
                  }
                  selectedComparisonImageIds.add(image.id);
                } else {
                  selectedComparisonImageIds.delete(image.id);
                }
                updateComparisonSelectionUI();
              });
              const compareLabel = document.createElement("span");
              compareLabel.textContent = activeModule === "duplicates"
                ? "Verify this image"
                : image.original_name;
              compareChoice.append(checkbox, compareLabel);

              const setReferenceButton = document.createElement("button");
              setReferenceButton.type = "button";
              setReferenceButton.textContent =
                image.id === referenceImage.value ? "In reference box" : "Choose as reference";
              setReferenceButton.disabled = image.id === referenceImage.value;
              setReferenceButton.addEventListener("click", () => {
                referenceImage.value = image.id;
                referenceImage.dispatchEvent(new Event("change"));
              });
              setReferenceButton.dataset.imageId = image.id;
              setReferenceButton.hidden = activeModule !== "manipulation";

              const deleteImageButton = document.createElement("button");
              deleteImageButton.type = "button";
              deleteImageButton.className = "delete-button";
              deleteImageButton.textContent = "Delete image";
              deleteImageButton.addEventListener("click", async () => {
                const confirmed = window.confirm(
                  `Delete “${image.original_name}” from this session? This cannot be undone.`
                );
                if (!confirmed) return;
                deleteImageButton.disabled = true;
                try {
                  const deletion = await fetch(
                    `/api/images/${encodeURIComponent(image.id)}`,
                    { method: "DELETE" }
                  );
                  const result = await deletion.json();
                  if (!deletion.ok) throw new Error(result.detail || "Could not delete the image.");
                  await loadSessionImages(uploadSession.value);
                } catch (error) {
                  uploadMessage.textContent = error.message;
                  deleteImageButton.disabled = false;
                }
              });

              if (activeModule === "manipulation") {
                const imageActions = document.createElement("div");
                imageActions.className = "image-result-actions";
                imageActions.append(setReferenceButton, deleteImageButton);
                card.append(thumbnail, title, technicalDetails, compareChoice, imageActions);
              } else {
                card.append(thumbnail, title, details, hash, compareChoice, setReferenceButton, deleteImageButton);
              }
              uploadedImages.appendChild(card);
            }
            updateComparisonSelectionUI();
          }

          function describeAlignment(result) {
            if (result.alignment_matches === null) {
              return "The images had the same displayed dimensions, so they were compared directly.";
            }
            return "The images were automatically lined up for comparison. About " +
              `${result.overlap_percent.toFixed(1)}% of the reference image could be matched. ` +
              "Please review the overlay because the alignment may not be exact.";
          }

          function renderOcrText(element, text, changedWords) {
            element.replaceChildren();
            const parts = text.match(/\S+|\s+/g) || [];
            let wordIndex = 0;

            for (const part of parts) {
              if (/^\s+$/.test(part)) {
                element.appendChild(document.createTextNode(part));
                continue;
              }

              if (changedWords[wordIndex]) {
                const mark = document.createElement("mark");
                mark.textContent = part;
                element.appendChild(mark);
              } else {
                element.appendChild(document.createTextNode(part));
              }
              wordIndex += 1;
            }
          }

          function formatExtractedOcrText(text) {
            return text
              .split(/\r?\n/)
              .map((line) => line.replace(/[ \t]+/g, " ").trim())
              .filter(Boolean)
              .join("\n");
          }

          sessionForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            message.textContent = "";

            const name = sessionName.value.trim();

            if (!name) {
              message.textContent = "Enter a session name first.";
              return;
            }

            try {
              const response = await fetch("/api/sessions", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ name, module_key: activeModule })
              });

              if (!response.ok) {
                throw new Error("Could not create the session.");
              }

              const createdSession = await response.json();
              await loadSessions();
              uploadSession.value = createdSession.id;
              await loadSessionImages(createdSession.id);
              sessionForm.reset();
              sessionForm.closest("details").open = false;
              if (deleteActiveSessionButton) deleteActiveSessionButton.disabled = false;
            } catch (error) {
              message.textContent = error.message;
            }
          });

          imageFiles.addEventListener("change", (event) => {
            const files = Array.from(event.target.files);

            selectedFilesMessage.textContent = files.length
              ? `${files.length} image${files.length === 1 ? "" : "s"} selected`
              : "No images selected yet.";
            if (files.length) uploadForm.requestSubmit();
          });

          uploadSession.addEventListener("change", async () => {
            uploadMessage.textContent = "";
            if (deleteActiveSessionButton) {
              deleteActiveSessionButton.disabled = !uploadSession.value;
            }

            try {
              await loadSessionImages(uploadSession.value, activeOcrTask);
            } catch (error) {
              uploadMessage.textContent = error.message;
            }
          });

          deleteActiveSessionButton?.addEventListener("click", async () => {
            const sessionId = uploadSession.value;
            if (!sessionId) {
              message.textContent = "Choose a session to delete first.";
              return;
            }
            const sessionName = uploadSession.selectedOptions[0]?.textContent || "this session";
            const confirmed = window.confirm(
              `Delete the session “${sessionName}” and all its uploaded images? This cannot be undone.`
            );
            if (!confirmed) return;

            deleteActiveSessionButton.disabled = true;
            message.textContent = "";
            try {
              const response = await fetch(
                `/api/sessions/${encodeURIComponent(sessionId)}`,
                { method: "DELETE" }
              );
              const result = await response.json();
              if (!response.ok) {
                throw new Error(result.detail || "Could not delete the session.");
              }
              uploadSession.value = "";
              await loadSessionImages("");
              await loadSessions();
              message.textContent = "Session deleted. Create or select another session to continue.";
            } catch (error) {
              message.textContent = error.message;
              deleteActiveSessionButton.disabled = false;
            }
          });

          referenceImage.addEventListener("change", () => {
            updateReferencePreview();
            selectedComparisonImageIds.delete(referenceImage.value);
            resetReferenceConfirmation();
            for (const imageCard of uploadedImages.querySelectorAll(".image-result")) {
              const button = imageCard.querySelector("button[data-image-id]");
              const isSelected = button.dataset.imageId === referenceImage.value;
              button.textContent = isSelected
                ? "In reference box"
                : "Choose as reference";
              button.disabled = isSelected;
            }
          });

          confirmReferenceButton.addEventListener("click", () => {
            if (!referenceImage.value) {
              referenceConfirmationMessage.textContent =
                "Choose an image before confirming the reference.";
              return;
            }
            confirmedReferenceImageId = referenceImage.value;
            showConfirmedReference();
          });

          compareSelectedButton.addEventListener("click", compareSelectedImages);

          deleteCollectionButton.addEventListener("click", async () => {
            const sessionId = uploadSession.value;
            if (!sessionId || activeSessionImages.length === 0) return;
            const confirmed = window.confirm(
              `Delete all ${activeSessionImages.length} images in this session? The session itself will remain.`
            );
            if (!confirmed) return;
            deleteCollectionButton.disabled = true;
            try {
              const deletion = await fetch(
                `/api/sessions/${encodeURIComponent(sessionId)}/images`,
                { method: "DELETE" }
              );
              const result = await deletion.json();
              if (!deletion.ok) throw new Error(result.detail || "Could not delete the collection.");
              await loadSessionImages(sessionId);
              uploadMessage.textContent = `${result.images_deleted} image${result.images_deleted === 1 ? "" : "s"} deleted. The session is still available.`;
            } catch (error) {
              uploadMessage.textContent = error.message;
              deleteCollectionButton.disabled = activeSessionImages.length === 0;
            }
          });

          uploadForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            uploadMessage.textContent = "";

            const sessionId = uploadSession.value;
            const files = Array.from(imageFiles.files);

            if (!sessionId) {
              uploadMessage.textContent = "Choose a session first.";
              return;
            }

            if (files.length === 0) {
              uploadMessage.textContent = "Choose at least one image.";
              return;
            }

            const formData = new FormData();

            for (const file of files) {
              formData.append("files", file);
            }

            try {
              const response = await fetch(
                `/api/sessions/${encodeURIComponent(sessionId)}/images`,
                {
                  method: "POST",
                  body: formData
                }
              );

              const result = await response.json();

              if (!response.ok) {
                throw new Error(result.detail || "Upload failed.");
              }

              uploadMessage.textContent =
                `${result.length} image${result.length === 1 ? "" : "s"} uploaded. ` +
                "SHA-256 hashes and image metadata were recorded.";

              await loadSessionImages(sessionId);

              imageFiles.value = "";
              selectedFilesMessage.textContent = "No images selected yet.";
            } catch (error) {
              uploadMessage.textContent = error.message;
            }
          });

          ocrSessionSelect.addEventListener("change", async () => {
            uploadSession.value = ocrSessionSelect.value;
            try {
              await loadSessionImages(uploadSession.value, activeOcrTask);
            } catch (error) {
              const message = document.querySelector(`[data-ocr-upload-task="${activeOcrTask}"] + .ocr-task-upload-message`);
              if (message) message.textContent = error.message;
            }
          });

          for (const uploadForm of document.querySelectorAll(".ocr-task-upload-form")) {
            uploadForm.addEventListener("submit", async (event) => {
              event.preventDefault();
              const task = uploadForm.dataset.ocrUploadTask;
              const fileInput = uploadForm.querySelector(".ocr-task-file");
              const message = uploadForm.nextElementSibling;
              const submitButton = uploadForm.querySelector('button[type="submit"]');
              const files = Array.from(fileInput.files);
              message.textContent = "";
              if (!files.length) {
                message.textContent = "Choose a document image first.";
                return;
              }
              submitButton.disabled = true;
              submitButton.textContent = "Uploading…";
              try {
                let sessionId = uploadSession.value || ocrSessionSelect.value;
                if (!sessionId) {
                  const created = await fetch("/api/sessions", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ name: "OCR document workspace", module_key: "ocr" })
                  });
                  const session = await readOcrResponse(created, "Could not create the workspace.");
                  sessionId = session.id;
                  await loadSessions();
                }
                const formData = new FormData();
                files.forEach((file) => formData.append("files", file));
                const response = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}/images?ocr_task=${encodeURIComponent(task)}`, {
                  method: "POST", body: formData
                });
                const uploaded = await readOcrResponse(response, "Could not upload the document.");
                uploadSession.value = sessionId;
                ocrSessionSelect.value = sessionId;
                fileInput.value = "";
                await loadSessionImages(sessionId, task);
                message.textContent = `${uploaded.length} document${uploaded.length === 1 ? "" : "s"} uploaded.`;
              } catch (error) {
                message.textContent = error.message;
              } finally {
                submitButton.disabled = false;
                submitButton.textContent = "Upload document";
              }
            });
          }

          ocrForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            ocrMessage.textContent = "";
            ocrResults.hidden = true;

            if (!ocrImage.value) {
              ocrMessage.textContent = "Choose an uploaded image first.";
              return;
            }

            ocrButton.disabled = true;
            ocrMessage.textContent = "Extracting text…";
            try {
              const query = new URLSearchParams({ language: ocrLanguage.value });
              const response = await fetch(
                `/api/images/${encodeURIComponent(ocrImage.value)}/ocr?${query}`
              );
              const result = await readOcrResponse(response, "Could not extract text.");

              ocrText.textContent = formatExtractedOcrText(result.text || "") ||
                "No text was recognized.";
              ocrConfidenceScore.textContent = result.average_word_confidence === null
                ? "Not available"
                : `${result.average_word_confidence}%`;
              ocrConfidence.textContent = result.confidence_note;
              if (result.average_word_confidence !== null) {
                ocrIntelligenceConfidence.textContent = `${result.average_word_confidence}%`;
                ocrIntelligenceBar.style.width = `${Math.max(0, Math.min(100, result.average_word_confidence))}%`;
              }
              ocrUncertainWords.replaceChildren();

              if (result.uncertain_words.length === 0) {
                ocrUncertainWords.textContent =
                  "No recognized words fell below the review threshold.";
              } else {
                for (const item of result.uncertain_words) {
                  const word = document.createElement("span");
                  word.className = "uncertain-word";
                  word.textContent = `${item.text} (${item.confidence}%)`;
                  ocrUncertainWords.appendChild(word);
                }
              }

              ocrMessage.textContent = `OCR finished for ${result.original_name}.`;
              ocrResults.hidden = false;
              openOcrResults();
            } catch (error) {
              ocrMessage.textContent = error.message;
            } finally {
              ocrButton.disabled = false;
            }
          });

          ocrOfficialForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            ocrOfficialMessage.textContent = "";
            ocrOfficialResults.hidden = true;
            ocrOfficialResults.replaceChildren();
            if (!uploadSession.value || !ocrOfficialImage.value) {
              ocrOfficialMessage.textContent = "Choose a session and an uploaded document first.";
              return;
            }
            ocrOfficialButton.disabled = true;
            ocrOfficialButton.textContent = "Checking private records…";
            ocrOfficialMessage.textContent = "Extracting text and comparing it with private official records…";
            try {
              const response = await fetch(
                `/api/sessions/${encodeURIComponent(uploadSession.value)}/ocr/verify-official-document`,
                {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    image_id: ocrOfficialImage.value,
                    language: ocrOfficialLanguage.value
                  })
                }
              );
              const result = await readOcrResponse(response, "Could not verify this document.");

              const card = document.createElement("article");
              card.className = `official-document-result ${result.outcome || "review"}`;
              const status = document.createElement("p");
              status.className = "official-document-status";
              status.textContent = result.outcome === "verified" ? "VERIFIED" : result.outcome === "no_record" ? "NO RECORD FOUND" : "REVIEW NEEDED";
              const title = document.createElement("h3");
              title.textContent = result.title;
              const summary = document.createElement("p");
              summary.textContent = result.summary;
              const confidence = document.createElement("p");
              confidence.className = "official-document-meta";
              confidence.textContent = result.text_similarity === null
                ? `OCR confidence: ${result.submitted_average_confidence ?? "unavailable"}%.`
                : `Text similarity: ${result.text_similarity}% · OCR confidence: ${result.submitted_average_confidence ?? "unavailable"}%.`;
              card.append(status, title, summary, confidence);

              if (result.field_checks?.length) {
                const checksTitle = document.createElement("h4");
                checksTitle.textContent = "Field checks";
                const checks = document.createElement("div");
                checks.className = "official-document-checks";
                const checkMessages = {
                  matches: "matches official record",
                  different: "value differs from official record",
                  missing: "not detected in submitted text (may be missing or unreadable)"
                };
                for (const check of result.field_checks) {
                  const item = document.createElement("div");
                  item.className = `field-check ${check.status}`;
                  const submittedValues = check.status === "different" && Array.isArray(check.submitted)
                    ? check.submitted.filter(value => typeof value === "string" && value.trim())
                    : [];
                  const submittedText = submittedValues.length
                    ? ` · submitted OCR: ${submittedValues.join(", ")}`
                    : "";
                  item.textContent = `${check.field}: ${checkMessages[check.status] || "requires manual review"}${submittedText}`;
                  checks.appendChild(item);
                }
                card.append(checksTitle, checks);
              }
              const next = document.createElement("p");
              next.className = "official-document-next-step";
              next.textContent = `Next step: ${result.next_step}`;
              const privacy = document.createElement("p");
              privacy.className = "official-document-privacy";
              privacy.textContent = "The matched official document remains private and is not displayed or downloadable.";
              card.append(next, privacy);
              ocrOfficialResults.appendChild(card);
              ocrOfficialResults.hidden = false;
              if (result.submitted_average_confidence !== null) {
                ocrIntelligenceConfidence.textContent = `${result.submitted_average_confidence}%`;
                ocrIntelligenceBar.style.width = `${Math.max(0, Math.min(100, result.submitted_average_confidence))}%`;
              }
              openOcrResults();
              ocrOfficialMessage.textContent = "Official document verification completed.";
            } catch (error) {
              ocrOfficialMessage.textContent = error.message;
            } finally {
              ocrOfficialButton.disabled = false;
              ocrOfficialButton.textContent = "Verify official document";
            }
          });

          ocrCompareForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            ocrCompareMessage.textContent = "";
            ocrCompareResults.hidden = true;
            ocrChangeList.replaceChildren();

            if (ocrReferenceImage.value === ocrComparisonImage.value) {
              ocrCompareMessage.textContent =
                "Choose two different images to compare.";
              return;
            }

            ocrCompareButton.disabled = true;
            ocrCompareMessage.textContent = "Running OCR on both images…";
            try {
              const response = await fetch(
                `/api/sessions/${encodeURIComponent(uploadSession.value)}/ocr/compare`,
                {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    reference_image_id: ocrReferenceImage.value,
                    comparison_image_id: ocrComparisonImage.value,
                    language: ocrCompareLanguage.value
                  })
                }
              );
              const result = await readOcrResponse(response, "Could not compare extracted text.");

              ocrCompareNote.textContent = result.confidence_note +
                ` Reference OCR confidence: ${result.reference_average_confidence ?? "unavailable"}%.` +
                ` Compared image OCR confidence: ${result.comparison_average_confidence ?? "unavailable"}%.`;
              renderOcrText(
                ocrReferenceText,
                result.reference_text || "No text was recognized.",
                result.reference_word_changed || []
              );
              renderOcrText(
                ocrComparisonText,
                result.comparison_text || "No text was recognized.",
                result.comparison_word_changed || []
              );

              if (result.changes.length === 0) {
                const noChanges = document.createElement("p");
                noChanges.textContent =
                  "No word differences were found in the OCR output. This does not prove the images are identical.";
                ocrChangeList.appendChild(noChanges);
              } else {
                for (const change of result.changes) {
                  const card = document.createElement("article");
                  card.className = "ocr-change";
                  const heading = document.createElement("strong");
                  heading.textContent = change.action[0].toUpperCase() +
                    change.action.slice(1) + " text";

                  const pair = document.createElement("div");
                  pair.className = "ocr-change-pair";
                  const referenceSide = document.createElement("div");
                  const referenceLabel = document.createElement("strong");
                  referenceLabel.textContent = "Reference";
                  const referenceWords = document.createElement("p");
                  referenceWords.textContent =
                    change.reference_words.join(" ") || "—";
                  referenceSide.append(referenceLabel, referenceWords);

                  const comparisonSide = document.createElement("div");
                  const comparisonLabel = document.createElement("strong");
                  comparisonLabel.textContent = "Compared image";
                  const comparisonWords = document.createElement("p");
                  comparisonWords.textContent =
                    change.comparison_words.join(" ") || "—";
                  comparisonSide.append(comparisonLabel, comparisonWords);

                  pair.append(referenceSide, comparisonSide);
                  card.append(heading, pair);
                  ocrChangeList.appendChild(card);
                }
              }

              ocrCompareMessage.textContent =
                `Compared ${result.reference_image} with ${result.comparison_image}.`;
              ocrCompareResults.hidden = false;
              openOcrResults();
            } catch (error) {
              ocrCompareMessage.textContent = error.message;
            } finally {
              ocrCompareButton.disabled = false;
            }
          });

          findDuplicatesButton.addEventListener("click", async () => {
            duplicatePanel.hidden = false;
            if (activeModule === "duplicates") {
              duplicateMessage.textContent = "";
              duplicateResults.replaceChildren();
              if (!uploadSession.value) {
                duplicateMessage.textContent = "Choose a session first.";
                return;
              }
              if (selectedComparisonImageIds.size !== 1) {
                duplicateMessage.textContent = "Select exactly one image to verify.";
                return;
              }

              const imageId = [...selectedComparisonImageIds][0];
              const image = activeSessionImages.find((item) => item.id === imageId);
              findDuplicatesButton.disabled = true;
              findDuplicatesButton.textContent = "Checking official library…";
              duplicateMessage.textContent = "Checking the selected image against private official records…";
              try {
                const response = await fetch(
                  `/api/sessions/${encodeURIComponent(uploadSession.value)}/verify-official-image`,
                  {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ image_id: imageId })
                  }
                );
                const result = await response.json();
                if (!response.ok) {
                  throw new Error(result.detail || "Could not verify this image.");
                }

                duplicateMessage.textContent = "Verification completed. Official reference images remain private.";
                const card = document.createElement("article");
                card.className = `official-verification-result ${result.outcome || "inconclusive"}`;

                const status = document.createElement("span");
                status.className = "official-verification-status";
                status.textContent = {
                  confirmed: "CONFIRMED MATCH",
                  likely_match: "LIKELY MATCH",
                  review: "REVIEW NEEDED",
                  inconclusive: "INCONCLUSIVE",
                  no_match: "NO MATCH FOUND"
                }[result.outcome] || "VERIFICATION RESULT";

                const body = document.createElement("div");
                body.className = "official-verification-body";
                const title = document.createElement("h3");
                title.textContent = result.title;
                const summary = document.createElement("p");
                summary.textContent = result.summary;
                const nextStep = document.createElement("p");
                nextStep.className = "official-verification-next-step";
                nextStep.textContent = `What to do next: ${result.next_step}`;
                body.append(summary, nextStep);

                const hero = document.createElement("header");
                hero.className = "official-verification-hero";
                const icon = document.createElement("span");
                icon.className = "official-verification-icon";
                icon.textContent = {
                  confirmed: "✓",
                  likely_match: "✓",
                  review: "!",
                  inconclusive: "?",
                  no_match: "–"
                }[result.outcome] || "?";
                const heroText = document.createElement("div");
                heroText.append(status, title);
                hero.append(icon, heroText);

                const details = document.createElement("div");
                details.className = "official-verification-details";

                if (image) {
                  const submitted = document.createElement("div");
                  submitted.className = "official-verification-submitted";
                  const thumbnail = document.createElement("img");
                  thumbnail.src = `/api/images/${encodeURIComponent(image.id)}/thumbnail`;
                  thumbnail.alt = `Submitted image: ${image.original_name}`;
                  const caption = document.createElement("span");
                  caption.textContent = `Submitted image: ${image.original_name}`;
                  submitted.append(thumbnail, caption);
                  details.appendChild(submitted);
                }
                details.appendChild(body);

                const privacy = document.createElement("p");
                privacy.className = "official-verification-privacy";
                privacy.textContent = "For privacy and security, the matched official image is not displayed or made available for download.";
                card.append(hero, details, privacy);
                duplicateResults.appendChild(card);
              } catch (error) {
                duplicateMessage.textContent = error.message;
              } finally {
                findDuplicatesButton.textContent = "Verify selected image";
                updateComparisonSelectionUI();
              }
              return;
            }
            duplicateMessage.textContent = "";
            duplicateResults.replaceChildren();
            if (!uploadSession.value) {
              duplicateMessage.textContent = "Choose a session first.";
              return;
            }

            findDuplicatesButton.disabled = true;
            try {
              const response = await fetch(
                `/api/sessions/${encodeURIComponent(uploadSession.value)}/duplicates`
              );
              const result = await response.json();
              if (!response.ok) {
                throw new Error(result.detail || "Could not check this collection for duplicates.");
              }

              const exactGroups = result.groups.filter((group) => group.match_type === "exact");
              const likelyCopyGroups = result.groups.filter((group) => group.match_type === "likely_copy");
              const similarSceneGroups = result.groups.filter((group) => group.match_type === "similar_scene");
              if (result.groups.length === 0) {
                duplicateMessage.textContent =
                  `No exact copies, likely reused photos, or strong similar-scene matches were found among ${result.images_checked} images. Very small crops or heavily changed photos may be missed.`;
              } else {
                const matchedImageCount = new Set(
                  result.groups.flatMap((group) => group.images.map((image) => image.id))
                ).size;
                duplicateMessage.textContent =
                  `Found ${result.groups.length} image group${result.groups.length === 1 ? "" : "s"} among ${result.images_checked} images (${matchedImageCount} images appear in a group): ` +
                  `${exactGroups.length} exact-copy, ${likelyCopyGroups.length} likely photo-reuse, and ${similarSceneGroups.length} similar-scene groups. Review each group before deciding.`;
              }

              const summary = document.createElement("div");
              summary.className = "duplicate-summary";
              const summaryTitle = document.createElement("strong");
              summaryTitle.textContent = "Collection check";
              const summaryMethod = document.createElement("p");
              summaryMethod.textContent =
                `Checked ${result.images_checked} photos using file fingerprints and visual feature alignment (${result.feature_comparisons || 0} image pairs checked for shared details). Similar-scene results may be separate photos of the same place or event.`;
              summary.append(summaryTitle, summaryMethod);
              duplicateResults.appendChild(summary);

              for (const [groupTitle, groups, matchType] of [
                ["Exact file copies", exactGroups, "exact"],
                ["Likely reused photos", likelyCopyGroups, "likely_copy"],
                ["Similar scenes to review", similarSceneGroups, "similar_scene"]
              ]) {
                if (groups.length === 0) continue;
                const section = document.createElement("section");
                section.className = `duplicate-group-section ${matchType}`;
                const sectionHeading = document.createElement("h3");
                sectionHeading.textContent = `${groupTitle} (${groups.length})`;
                section.appendChild(sectionHeading);
                for (const group of groups) {
                  const card = document.createElement("details");
                  card.className = `duplicate-result duplicate-group ${matchType}`;
                  const groupSummary = document.createElement("summary");
                  groupSummary.className = "duplicate-group-summary";
                  const preview = document.createElement("span");
                  preview.className = "duplicate-group-preview";
                  for (const image of group.images.slice(0, 3)) {
                    const thumbnail = document.createElement("img");
                    thumbnail.src = `/api/images/${encodeURIComponent(image.id)}/thumbnail`;
                    thumbnail.alt = "";
                    thumbnail.loading = "lazy";
                    preview.appendChild(thumbnail);
                  }
                  const count = document.createElement("span");
                  count.className = "duplicate-group-count";
                  count.textContent = `${group.images.length} images`;
                  preview.appendChild(count);

                  const titleAndText = document.createElement("span");
                  titleAndText.className = "duplicate-group-label";
                  const title = document.createElement("strong");
                  const groupTitleByType = {
                    exact: "Exact copy",
                    likely_copy: "Likely reused photo",
                    similar_scene: "Similar scene"
                  };
                  title.textContent = `${groupTitleByType[matchType]} · ${group.images.length} images`;
                  const explanation = document.createElement("span");
                  if (matchType === "exact") {
                    explanation.textContent = "The uploaded file contents match exactly.";
                  } else {
                    explanation.textContent = group.matched_pairs[0]?.reason ||
                      "The images share visual details. Review them side by side to decide whether they are copies or separate photos.";
                  }
                  titleAndText.append(title, explanation);
                  groupSummary.append(preview, titleAndText);
                  card.appendChild(groupSummary);

                  const body = document.createElement("div");
                  body.className = "duplicate-group-body";
                  const imageList = document.createElement("div");
                  imageList.className = "duplicate-images";
                  const imagesById = new Map(group.images.map((image) => [image.id, image]));
                  for (const image of group.images) {
                    const figure = document.createElement("figure");
                    const thumbnail = document.createElement("img");
                    thumbnail.src = `/api/images/${encodeURIComponent(image.id)}/thumbnail`;
                    thumbnail.alt = `Image: ${image.original_name}`;
                    thumbnail.loading = "lazy";
                    const caption = document.createElement("figcaption");
                    caption.textContent = image.original_name;
                    const dimensions = document.createElement("small");
                    const sizeKB = Number.isFinite(image.size_bytes)
                      ? `${(image.size_bytes / 1024).toFixed(1)} KB`
                      : "File size unavailable";
                    dimensions.textContent =
                      `${image.width} × ${image.height} pixels · ${image.image_format || "Image"} · ${sizeKB}`;
                    figure.append(thumbnail, caption, dimensions);
                    imageList.appendChild(figure);
                  }
                  body.appendChild(imageList);

                  const pairHeading = document.createElement("h4");
                  pairHeading.textContent = "Review image pairs";
                  body.appendChild(pairHeading);
                  for (const pair of group.matched_pairs) {
                    const first = imagesById.get(pair.first_image_id);
                    const second = imagesById.get(pair.second_image_id);
                    if (!first || !second) continue;
                    const pairReview = document.createElement("details");
                    pairReview.className = "duplicate-pair-review";
                    const pairSummary = document.createElement("summary");
                    pairSummary.textContent = `${first.original_name} ↔ ${second.original_name}`;
                    const pairNote = document.createElement("p");
                    if (matchType === "exact") {
                      pairNote.textContent = "These files are byte-for-byte identical. You can still open a visual comparison to review their contents.";
                    } else if (matchType === "likely_copy") {
                      const overlap = pair.aligned_details
                        ? ` The alignment found about ${pair.overlap_first}% of one image and ${pair.overlap_second}% of the other overlapping.`
                        : " The overall visual fingerprint is very close.";
                      pairNote.textContent = `${pair.reason}${overlap} This is a review clue, not a conclusion about why the images differ.`;
                    } else {
                      pairNote.textContent = `${pair.reason} Similarity alone does not mean the photos are duplicates.`;
                    }
                    const compareButton = document.createElement("button");
                    compareButton.type = "button";
                    compareButton.className = "duplicate-compare-button";
                    compareButton.textContent = "View visual differences";
                    const comparisonOutput = document.createElement("div");
                    comparisonOutput.className = "duplicate-pair-output";
                    compareButton.addEventListener("click", async () => {
                      compareButton.disabled = true;
                      compareButton.textContent = "Comparing images…";
                      comparisonOutput.replaceChildren();
                      try {
                        const comparisonResponse = await fetch(
                          `/api/sessions/${encodeURIComponent(uploadSession.value)}/compare`,
                          {
                            method: "POST",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({
                              reference_image_id: first.id,
                              comparison_image_id: second.id
                            })
                          }
                        );
                        const comparison = await comparisonResponse.json();
                        if (!comparisonResponse.ok) {
                          throw new Error(comparison.detail || "Could not compare these images.");
                        }
                        appendPairResult(comparisonOutput, comparison, first.id, second.id);
                        compareButton.textContent = "Refresh visual comparison";
                      } catch (error) {
                        const errorMessage = document.createElement("p");
                        errorMessage.setAttribute("role", "alert");
                        errorMessage.textContent = error.message;
                        comparisonOutput.appendChild(errorMessage);
                        compareButton.textContent = "Try comparison again";
                      } finally {
                        compareButton.disabled = false;
                      }
                    });
                    pairReview.append(pairSummary, pairNote, compareButton, comparisonOutput);
                    body.appendChild(pairReview);
                  }
                  card.appendChild(body);
                  section.appendChild(card);
                }
                duplicateResults.appendChild(section);
              }

            } catch (error) {
              duplicateMessage.textContent = error.message;
            } finally {
              findDuplicatesButton.disabled = false;
            }
          });

          async function initializeWorkspace() {
            try {
              await loadSessions();
              if (!uploadSession.value && uploadSession.options.length > 1) {
                uploadSession.value = uploadSession.options[1].value;
                ocrSessionSelect.value = uploadSession.value;
              }
              if (!uploadSession.value) {
                const response = await fetch("/api/sessions", {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    name: `${moduleProfiles[initialModule]?.title || "Image analysis"} workspace`,
                    module_key: initialModule
                  })
                });
                const created = await response.json();
                if (!response.ok) throw new Error(created.detail || "Could not prepare the analysis workspace.");
                await loadSessions();
                uploadSession.value = created.id;
                ocrSessionSelect.value = created.id;
              }
              await loadSessionImages(uploadSession.value);
            } catch (error) {
              uploadMessage.textContent = error.message;
            }
          }

          initializeWorkspace();
