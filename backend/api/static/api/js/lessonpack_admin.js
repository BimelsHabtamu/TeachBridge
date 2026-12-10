(function () {
    "use strict";

    // Crisp inline SVG flags (works offline and on Windows where flag emojis render as letters)
    var FLAG_SVGS = {
        CM: '<svg class="yia-flag-svg" viewBox="0 0 30 20" aria-hidden="true">' +
            '<rect width="10" height="20" x="0" fill="#007A5E"/>' +
            '<rect width="10" height="20" x="10" fill="#CE1126"/>' +
            '<rect width="10" height="20" x="20" fill="#FCD116"/>' +
            '<polygon points="15,6.5 15.9,9.2 18.7,9.2 16.4,10.8 17.3,13.5 15,11.8 12.7,13.5 13.6,10.8 11.3,9.2 14.1,9.2" fill="#FCD116"/>' +
            '</svg>',
        ET: '<svg class="yia-flag-svg" viewBox="0 0 30 20" aria-hidden="true">' +
            '<rect width="30" height="6.67" y="0" fill="#078930"/>' +
            '<rect width="30" height="6.67" y="6.67" fill="#FCDD09"/>' +
            '<rect width="30" height="6.67" y="13.33" fill="#DA121A"/>' +
            '<circle cx="15" cy="10" r="4" fill="#0F47AF"/>' +
            '<polygon points="15,7.2 15.7,9.2 17.8,9.2 16.1,10.4 16.7,12.4 15,11.2 13.3,12.4 13.9,10.4 12.2,9.2 14.3,9.2" fill="#FCDD09"/>' +
            '</svg>',
        GH: '<svg class="yia-flag-svg" viewBox="0 0 30 20" aria-hidden="true">' +
            '<rect width="30" height="6.67" y="0" fill="#CE1126"/>' +
            '<rect width="30" height="6.67" y="6.67" fill="#FCD116"/>' +
            '<rect width="30" height="6.67" y="13.33" fill="#006B3F"/>' +
            '<polygon points="15,7 15.8,9.4 18.3,9.4 16.3,10.9 17.1,13.3 15,11.8 12.9,13.3 13.7,10.9 11.7,9.4 14.2,9.4" fill="#000000"/>' +
            '</svg>',
        KE: '<svg class="yia-flag-svg" viewBox="0 0 30 20" aria-hidden="true">' +
            '<rect width="30" height="5.5" y="0" fill="#000000"/>' +
            '<rect width="30" height="1.5" y="5.5" fill="#FFFFFF"/>' +
            '<rect width="30" height="6" y="7" fill="#BB0000"/>' +
            '<rect width="30" height="1.5" y="13" fill="#FFFFFF"/>' +
            '<rect width="30" height="5.5" y="14.5" fill="#006600"/>' +
            '<ellipse cx="15" cy="10" rx="2.3" ry="4.4" fill="#BB0000" stroke="#FFFFFF" stroke-width="0.7"/>' +
            '</svg>',
        NG: '<svg class="yia-flag-svg" viewBox="0 0 30 20" aria-hidden="true">' +
            '<rect width="10" height="20" x="0" fill="#008751"/>' +
            '<rect width="10" height="20" x="10" fill="#FFFFFF"/>' +
            '<rect width="10" height="20" x="20" fill="#008751"/>' +
            '</svg>',
        RW: '<svg class="yia-flag-svg" viewBox="0 0 30 20" aria-hidden="true">' +
            '<rect width="30" height="10" y="0" fill="#20603D"/>' +
            '<rect width="30" height="10" y="0" fill="#00A1DE"/>' +
            '<rect width="30" height="5" y="10" fill="#FAD201"/>' +
            '<rect width="30" height="5" y="15" fill="#20603D"/>' +
            '<circle cx="24" cy="4.5" r="2" fill="#FAD201"/>' +
            '</svg>',
        SN: '<svg class="yia-flag-svg" viewBox="0 0 30 20" aria-hidden="true">' +
            '<rect width="10" height="20" x="0" fill="#00853F"/>' +
            '<rect width="10" height="20" x="10" fill="#FDEF42"/>' +
            '<rect width="10" height="20" x="20" fill="#E31B23"/>' +
            '<polygon points="15,6.8 15.8,9.3 18.4,9.3 16.3,10.9 17.1,13.4 15,11.9 12.9,13.4 13.7,10.9 11.6,9.3 14.2,9.3" fill="#00853F"/>' +
            '</svg>',
        ZA: '<svg class="yia-flag-svg" viewBox="0 0 30 20" aria-hidden="true">' +
            '<rect width="30" height="10" y="0" fill="#E03C31"/>' +
            '<rect width="30" height="10" y="10" fill="#001489"/>' +
            '<polygon points="0,0 13,10 0,20" fill="#000000"/>' +
            '<polygon points="0,2.5 10,10 0,17.5" fill="#FFB81C" fill-opacity="0.95"/>' +
            '<polygon points="0,4.5 7.5,10 0,15.5" fill="#000000"/>' +
            '<path d="M0,0 L12,9 L30,9 L30,11 L12,11 L0,20 L0,17 L10,10 L0,3 Z" fill="#007749"/>' +
            '</svg>',
        TZ: '<svg class="yia-flag-svg" viewBox="0 0 30 20" aria-hidden="true">' +
            '<rect width="30" height="20" fill="#1EB53A"/>' +
            '<polygon points="0,20 30,0 30,20" fill="#00A3DD"/>' +
            '<polygon points="0,16.5 25,0 30,0 30,3.5 5,20 0,20" fill="#FCD116"/>' +
            '<polygon points="0,18 27,0 30,0 30,2 3,20 0,20" fill="#000000"/>' +
            '</svg>',
        UG: '<svg class="yia-flag-svg" viewBox="0 0 30 20" aria-hidden="true">' +
            '<rect width="30" height="3.33" y="0" fill="#000000"/>' +
            '<rect width="30" height="3.33" y="3.33" fill="#FCDC04"/>' +
            '<rect width="30" height="3.33" y="6.67" fill="#D90000"/>' +
            '<rect width="30" height="3.33" y="10" fill="#000000"/>' +
            '<rect width="30" height="3.33" y="13.33" fill="#FCDC04"/>' +
            '<rect width="30" height="3.33" y="16.67" fill="#D90000"/>' +
            '<circle cx="15" cy="10" r="2.6" fill="#FFFFFF"/>' +
            '<circle cx="15" cy="10" r="1.2" fill="#D90000"/>' +
            '</svg>',
        OTHER: '<svg class="yia-globe-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">' +
            '<circle cx="12" cy="12" r="9"/>' +
            '<path d="M3.6 9h16.8M3.6 15h16.8M12 3a14 14 0 0 0 0 18M12 3a14 14 0 0 1 0 18"/>' +
            '</svg>'
    };

    function parseJsonAttr(el, attrName, fallback) {
        if (!el) return fallback;
        var raw = el.getAttribute(attrName);
        if (!raw) return fallback;
        try {
            return JSON.parse(raw);
        } catch (_err) {
            return fallback;
        }
    }

    function findFieldRow(input) {
        if (!input) return null;
        // Classic Django Admin uses .form-row; Unfold uses a flex container two levels up
        var classicRow = input.closest(".form-row");
        if (classicRow) return classicRow;
        if (input.parentElement && input.parentElement.parentElement) {
            return input.parentElement.parentElement;
        }
        return input.parentElement;
    }

    function toggleOtherField(selectEl, inputEl, otherValue, focusOnShow) {
        if (!selectEl || !inputEl) return;
        var row = findFieldRow(inputEl);
        var isOther = selectEl.value === otherValue;

        if (row) {
            row.style.display = isOther ? "" : "none";
        }
        inputEl.required = isOther;

        if (isOther) {
            if (focusOnShow) {
                setTimeout(function () {
                    inputEl.focus();
                }, 0);
            }
        } else if (focusOnShow) {
            // Clear stale custom value when user actively switches back to a preset
            inputEl.value = "";
        }
    }

    function rebuildGradeOptions(countrySelect, gradeSelect, countryGrades, allGrades, otherValue) {
        if (!countrySelect || !gradeSelect) return;

        var selectedCountry = countrySelect.value;
        var currentGrade = gradeSelect.value;
        var allowedGrades = (selectedCountry && countryGrades[selectedCountry])
            ? countryGrades[selectedCountry]
            : allGrades;

        var placeholderText = "--------- Select grade ---------";
        var otherText = "Other (Write your own)";

        // Preserve exact existing labels for placeholder & Other if present
        for (var i = 0; i < gradeSelect.options.length; i++) {
            var opt = gradeSelect.options[i];
            if (opt.value === "") placeholderText = opt.text;
            if (opt.value === otherValue) otherText = opt.text;
        }

        gradeSelect.innerHTML = "";

        var placeholderOpt = document.createElement("option");
        placeholderOpt.value = "";
        placeholderOpt.textContent = placeholderText;
        gradeSelect.appendChild(placeholderOpt);

        allowedGrades.forEach(function (g) {
            var opt = document.createElement("option");
            opt.value = g;
            opt.textContent = g;
            gradeSelect.appendChild(opt);
        });

        var otherOpt = document.createElement("option");
        otherOpt.value = otherValue;
        otherOpt.textContent = otherText;
        gradeSelect.appendChild(otherOpt);

        // Restore selection if still valid
        if (currentGrade === otherValue || allowedGrades.indexOf(currentGrade) !== -1) {
            gradeSelect.value = currentGrade;
        } else {
            gradeSelect.value = "";
        }
    }

    function flagEmojiToIso(raw) {
        if (!raw) return "";
        var trimmed = String(raw).trim();
        if (/^[A-Za-z]{2}$/.test(trimmed)) return trimmed.toLowerCase();
        var chars = Array.from(trimmed);
        var letters = "";
        for (var i = 0; i < chars.length && letters.length < 2; i++) {
            var cp = chars[i].codePointAt(0);
            if (cp >= 0x1F1E6 && cp <= 0x1F1FF) {
                letters += String.fromCharCode(65 + (cp - 0x1F1E6));
            }
        }
        return letters.length === 2 ? letters.toLowerCase() : "";
    }

    function createFlagElement(iso) {
        var img = document.createElement("img");
        img.className = "yia-flag-svg";
        img.src = "https://flagcdn.com/w40/" + iso + ".png";
        img.srcset = "https://flagcdn.com/w80/" + iso + ".png 2x";
        img.alt = iso.toUpperCase() + " flag";
        img.loading = "lazy";
        img.onerror = function () {
            var upper = iso.toUpperCase();
            if (FLAG_SVGS[upper]) {
                var holder = document.createElement("span");
                holder.innerHTML = FLAG_SVGS[upper];
                if (img.parentNode && holder.firstChild) {
                    img.parentNode.replaceChild(holder.firstChild, img);
                }
            } else {
                var badge = document.createElement("span");
                badge.className = "yia-flag-fallback";
                badge.textContent = upper;
                if (img.parentNode) {
                    img.parentNode.replaceChild(badge, img);
                }
            }
        };
        return img;
    }

    function initCountrySelect2(countrySelect, countryCodes, otherValue) {
        if (!window.django || !window.django.jQuery) return;
        var $ = window.django.jQuery;
        if (!$.fn || typeof $.fn.select2 !== "function") return;

        var $select = $(countrySelect);
        if ($select.hasClass("select2-hidden-accessible")) return;

        function renderCountryOption(state) {
            if (!state.id) return state.text;

            var wrapper = document.createElement("span");
            wrapper.className = "yia-flag-option";

            if (state.id === otherValue) {
                wrapper.innerHTML = FLAG_SVGS.OTHER;
                var otherSpan = document.createElement("span");
                otherSpan.textContent = "Other (Write your own)";
                wrapper.appendChild(otherSpan);
                return wrapper;
            }

            var iso = flagEmojiToIso(countryCodes[state.id]);
            if (iso) {
                wrapper.appendChild(createFlagElement(iso));
                var labelSpan = document.createElement("span");
                labelSpan.textContent = state.id;
                wrapper.appendChild(labelSpan);
                return wrapper;
            }

            wrapper.textContent = state.text;
            return wrapper;
        }

        $select.select2({
            templateResult: renderCountryOption,
            templateSelection: renderCountryOption,
            width: "100%"
        });

        var $container = $select.next(".select2-container");
        if ($container.length) {
            $container.attr("data-yia-country", "1");
        }
    }

    function initLessonPackAdminForm() {
        var countrySelect = document.getElementById("id_country");
        var customCountryInput = document.getElementById("id_custom_country");
        var gradeSelect = document.getElementById("id_grade");
        var customGradeInput = document.getElementById("id_custom_grade");
        var languageSelect = document.getElementById("id_language");
        var customLanguageInput = document.getElementById("id_custom_language");

        if (!countrySelect || !gradeSelect || !languageSelect) return;

        var otherValue = countrySelect.getAttribute("data-other-value") || "__other__";
        var countryGrades = parseJsonAttr(countrySelect, "data-country-grades", {});
        var allGrades = parseJsonAttr(countrySelect, "data-all-grades", []);
        var countryCodes = parseJsonAttr(countrySelect, "data-country-codes", {});

        // Initialize Select2 with colored SVG country flags
        initCountrySelect2(countrySelect, countryCodes, otherValue);

        // Initial sync on page load (handles both Add and Change / validation-error views)
        rebuildGradeOptions(countrySelect, gradeSelect, countryGrades, allGrades, otherValue);
        toggleOtherField(countrySelect, customCountryInput, otherValue, false);
        toggleOtherField(gradeSelect, customGradeInput, otherValue, false);
        toggleOtherField(languageSelect, customLanguageInput, otherValue, false);

        function onCountryChange() {
            toggleOtherField(countrySelect, customCountryInput, otherValue, true);
            rebuildGradeOptions(countrySelect, gradeSelect, countryGrades, allGrades, otherValue);
            toggleOtherField(gradeSelect, customGradeInput, otherValue, false);
        }

        // Bind both native and jQuery/Select2 change events
        if (window.django && window.django.jQuery) {
            window.django.jQuery(countrySelect).on("change", onCountryChange);
        } else {
            countrySelect.addEventListener("change", onCountryChange);
        }

        gradeSelect.addEventListener("change", function () {
            toggleOtherField(gradeSelect, customGradeInput, otherValue, true);
        });

        languageSelect.addEventListener("change", function () {
            toggleOtherField(languageSelect, customLanguageInput, otherValue, true);
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initLessonPackAdminForm);
    } else {
        initLessonPackAdminForm();
    }
})();
