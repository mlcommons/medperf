/*
 * Searchable entity pickers (see partials/searchable_select.html).
 *
 * Behaves like a select: clicking it opens a list of entities with a filter box.
 * Entities are fetched from /api/entity_search one page at a time, and more are
 * loaded as the user scrolls. Each entity has an info button showing some facts
 * about it. The chosen entity ID is stored in a hidden input, which is the
 * value submitted with the form.
 */

(function () {
    var PAGE_SIZE = 20;
    var DEBOUNCE_MS = 250;
    // Load the next page when the list is scrolled this close to its bottom (px)
    var LOAD_MORE_THRESHOLD = 60;

    /** Make a `.searchable-select` element (root) interactive. */
    function initSearchableSelect(root) {
        if (root.dataset.initialized === "true") return;
        root.dataset.initialized = "true";

        var hiddenInput = root.querySelector('input[type="hidden"]');
        var trigger = root.querySelector(".searchable-select-trigger");
        var valueEl = root.querySelector(".searchable-select-value");
        var chevron = root.querySelector(".searchable-select-chevron");
        var clearBtn = root.querySelector(".searchable-select-clear");
        var panel = root.querySelector(".searchable-select-panel");
        var queryInput = root.querySelector(".searchable-select-query");
        var resultsList = root.querySelector(".searchable-select-results");
        var statusEl = root.querySelector(".searchable-select-status");

        var entityType = root.dataset.entityType;
        var mineOnly = root.dataset.mineOnly === "true";
        var containerType = root.dataset.containerType || "";
        var allowedIds = root.dataset.allowedIds || "";
        var placeholder = root.dataset.placeholder || "Select…";

        var debounceTimer = null;
        var activeIndex = -1;
        // Query whose results are in the list (null: nothing loaded yet)
        var loadedQuery = null;
        var nextOffset = 0;
        var hasMore = false;
        var loading = false;
        var failed = false;
        // Incremented on each new search, so late answers of older ones are ignored
        var requestSeq = 0;
        // Entities in the list, by ID
        var loadedItems = {};

        function isOpen() {
            return !panel.classList.contains("hidden");
        }

        /** Notify the form that the selected value changed. */
        function dispatchChange() {
            hiddenInput.dispatchEvent(new Event("change", { bubbles: true }));
            hiddenInput.dispatchEvent(new Event("input", { bubbles: true }));
        }

        /** Show the selected entity (or the placeholder) in the closed select. */
        function showValue(label) {
            valueEl.textContent = label || placeholder;
            valueEl.classList.toggle("text-muted-fg", !label);
            valueEl.classList.toggle("text-ink", !!label);
            if (clearBtn) clearBtn.classList.toggle("hidden", !hiddenInput.value);
        }

        /** Show a message under the list, or hide it when message is empty. */
        function setStatus(message) {
            statusEl.textContent = message || "";
            statusEl.classList.toggle("hidden", !message);
        }

        function getOptions() {
            return resultsList.querySelectorAll(".searchable-select-option");
        }

        function openPanel() {
            if (trigger.disabled || isOpen()) return;
            panel.classList.remove("hidden");
            trigger.setAttribute("aria-expanded", "true");
            if (chevron) chevron.classList.add("rotate-180");
            queryInput.focus();
            if (loadedQuery !== queryInput.value.trim()) {
                search();
            } else {
                fillPanel();
            }
        }

        function closePanel(focusTrigger) {
            if (!isOpen()) return;
            panel.classList.add("hidden");
            trigger.setAttribute("aria-expanded", "false");
            if (chevron) chevron.classList.remove("rotate-180");
            setActive(-1);
            if (focusTrigger) trigger.focus();
        }

        /** Highlight the option at the given index (keyboard navigation). */
        function setActive(index) {
            var options = getOptions();
            activeIndex = index;
            options.forEach(function (opt, idx) {
                opt.classList.toggle("is-active", idx === index);
            });
            if (index >= 0 && options[index]) {
                options[index].scrollIntoView({ block: "nearest" });
                queryInput.setAttribute("aria-activedescendant", options[index].id);
            } else {
                queryInput.removeAttribute("aria-activedescendant");
            }
        }

        /** Text shown for an entity once selected, e.g. "name (ID: 3)". */
        function itemLabel(item) {
            return item.label || item.name || String(item.id);
        }

        /**
         * Select an entity: store its ID and show its label. The whole entity
         * (e.g. its state) is available to the page as `root.selectedItem`.
         */
        function selectOption(item) {
            hiddenInput.value = String(item.id);
            root.selectedItem = item;
            showValue(itemLabel(item));
            closePanel(true);
            dispatchChange();
        }

        /** Unselect the current entity. */
        function clearSelection() {
            hiddenInput.value = "";
            root.selectedItem = null;
            showValue("");
            markSelected();
            dispatchChange();
        }

        /** Mark the option of the selected entity, if it is in the list. */
        function markSelected() {
            getOptions().forEach(function (opt) {
                opt.setAttribute("aria-selected", opt.dataset.value === hiddenInput.value ? "true" : "false");
            });
        }

        /**
         * Fetch the entities matching the given options (restricted by the picker's
         * entity type, container type, allowed IDs and "mine only" settings).
         */
        function fetchResults(options) {
            var params = new URLSearchParams({
                entity_type: entityType,
                mine_only: mineOnly ? "true" : "false",
                limit: String(PAGE_SIZE),
            });
            if (containerType) params.append("container_type", containerType);
            if (allowedIds) params.append("ids", allowedIds);
            if (options.selectedId) {
                params.append("selected_id", String(options.selectedId));
            } else {
                if (options.query) params.append("q", options.query);
                params.append("offset", String(options.offset || 0));
            }

            return fetch("/api/entity_search?" + params.toString(), { credentials: "same-origin" })
                .then(function (res) {
                    if (!res.ok) throw new Error("Search failed");
                    return res.json();
                });
        }

        /** Build the details shown under an option when its info button is clicked. */
        function buildDetails(item) {
            var details = document.createElement("div");
            details.className = "searchable-select-details hidden mx-3 mb-2 rounded-lg bg-muted px-3 py-2 text-xs";

            var list = document.createElement("dl");
            list.className = "grid grid-cols-[auto_1fr] gap-x-3 gap-y-1";
            (item.details || []).forEach(function (fact) {
                var term = document.createElement("dt");
                term.className = "text-muted-fg";
                term.textContent = fact.label;
                var value = document.createElement("dd");
                value.className = "text-ink break-words min-w-0";
                value.textContent = fact.value;
                list.appendChild(term);
                list.appendChild(value);
            });
            details.appendChild(list);

            if (item.url) {
                var link = document.createElement("a");
                link.href = item.url;
                link.target = "_blank";
                link.rel = "noopener";
                link.className = "inline-flex items-center gap-1 mt-2 text-brand-accent hover:underline";
                link.innerHTML = 'Open details page <i class="fas fa-external-link-alt text-[10px]"></i>';
                details.appendChild(link);
            }
            return details;
        }

        /** Show or hide the details of an option. */
        function toggleDetails(li, infoBtn) {
            var details = li.querySelector(".searchable-select-details");
            var show = details.classList.contains("hidden");
            details.classList.toggle("hidden", !show);
            infoBtn.setAttribute("aria-expanded", show ? "true" : "false");
            infoBtn.classList.toggle("text-brand-accent", show);
        }

        /** Add the given entities at the end of the list. */
        function appendResults(items) {
            items.forEach(function (item) {
                loadedItems[String(item.id)] = item;
                var label = itemLabel(item);
                var li = document.createElement("li");
                li.id = resultsList.id + "-" + item.id;
                li.className = "searchable-select-option cursor-pointer";
                li.dataset.value = String(item.id);
                li.setAttribute("role", "option");

                var row = document.createElement("div");
                row.className = "flex items-center gap-2 pl-4 pr-2 py-2";

                var text = document.createElement("span");
                text.className = "flex-1 min-w-0";
                var name = document.createElement("span");
                name.className = "block truncate text-sm text-ink";
                name.textContent = item.name || label;
                var meta = document.createElement("span");
                meta.className = "block text-xs text-muted-fg";
                meta.textContent = "ID: " + item.id;
                text.appendChild(name);
                text.appendChild(meta);

                var check = document.createElement("i");
                check.className = "searchable-select-check fas fa-check text-brand-accent text-xs";
                check.setAttribute("aria-hidden", "true");

                var infoBtn = document.createElement("button");
                infoBtn.type = "button";
                infoBtn.tabIndex = -1;
                infoBtn.className = "searchable-select-info shrink-0 w-8 h-8 inline-flex items-center justify-center rounded-lg text-muted-fg hover:text-brand-accent hover:bg-card";
                infoBtn.setAttribute("aria-label", "Show details of " + (item.name || label));
                infoBtn.setAttribute("aria-expanded", "false");
                infoBtn.title = "Show details";
                infoBtn.innerHTML = '<i class="fas fa-info-circle"></i>';

                row.appendChild(text);
                row.appendChild(check);
                row.appendChild(infoBtn);
                li.appendChild(row);
                li.appendChild(buildDetails(item));

                li.addEventListener("click", function (e) {
                    if (e.target.closest(".searchable-select-info")) {
                        toggleDetails(li, infoBtn);
                        return;
                    }
                    if (e.target.closest(".searchable-select-details")) return;
                    selectOption(item);
                });
                resultsList.appendChild(li);
            });
            markSelected();
        }

        /** Show a message in place of the options (no results, errors). */
        function showEmpty(message) {
            var empty = document.createElement("li");
            empty.className = "px-4 py-3 text-sm text-muted-fg";
            empty.textContent = message;
            resultsList.appendChild(empty);
        }

        /** Update the message under the list after a page was loaded. */
        function updateStatus() {
            if (failed) setStatus("Couldn't load more. Scroll to retry.");
            else if (loading) setStatus(getOptions().length ? "Loading more…" : "Loading…");
            else if (hasMore) setStatus("Showing " + getOptions().length + " · scroll for more");
            else setStatus("");
        }

        /**
         * Load a page of entities matching the filter box. With reset, the list is
         * emptied and loading starts over; otherwise the next page is appended.
         */
        function loadPage(reset) {
            var query = queryInput.value.trim();
            if (reset) {
                requestSeq += 1;
                resultsList.innerHTML = "";
                loadedItems = {};
                resultsList.scrollTop = 0;
                activeIndex = -1;
                nextOffset = 0;
                hasMore = false;
                loading = false;
                loadedQuery = query;
            } else if (loading || !hasMore) {
                return;
            }

            var seq = requestSeq;
            loading = true;
            failed = false;
            updateStatus();
            fetchResults({ query: query, offset: nextOffset })
                .then(function (data) {
                    if (seq !== requestSeq) return;
                    loading = false;
                    var results = data.results || [];
                    hasMore = !!data.has_more;
                    nextOffset = data.next_offset != null ? data.next_offset : nextOffset + results.length;
                    appendResults(results);
                    // A page may hold no matches while more exist further on
                    if (!getOptions().length && !hasMore) {
                        showEmpty(query ? "No matches for “" + query + "”" : "Nothing available");
                    }
                    updateStatus();
                    fillPanel();
                })
                .catch(function () {
                    if (seq !== requestSeq) return;
                    loading = false;
                    failed = true;
                    if (!getOptions().length) {
                        loadedQuery = null;
                        showEmpty("Couldn't load the list. Type or reopen to retry.");
                        setStatus("");
                        return;
                    }
                    updateStatus();
                });
        }

        function search() {
            if (debounceTimer) clearTimeout(debounceTimer);
            loadPage(true);
        }

        /** Keep loading while the list isn't tall enough to scroll. */
        function fillPanel() {
            if (hasMore && !loading && isOpen() && resultsList.scrollHeight <= resultsList.clientHeight) {
                loadPage(false);
            }
        }

        function nearBottom() {
            return resultsList.scrollTop + resultsList.clientHeight >= resultsList.scrollHeight - LOAD_MORE_THRESHOLD;
        }

        resultsList.addEventListener("scroll", function () {
            if (!nearBottom()) return;
            if (failed) hasMore = true;
            loadPage(false);
        });

        if (root.dataset.selectedValue && !root.dataset.selectedLabel) {
            fetchResults({ selectedId: root.dataset.selectedValue })
                .then(function (data) {
                    var results = data.results || [];
                    if (results.length && hiddenInput.value === String(results[0].id)) {
                        root.selectedItem = results[0];
                        showValue(itemLabel(results[0]));
                        dispatchChange();
                    }
                })
                .catch(function () {});
        }

        trigger.addEventListener("click", function () {
            if (isOpen()) closePanel(true);
            else openPanel();
        });

        trigger.addEventListener("keydown", function (e) {
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
                e.preventDefault();
                openPanel();
            } else if (e.key.length === 1 && e.key !== " " && !e.ctrlKey && !e.metaKey && !e.altKey) {
                // Typing on the closed select starts filtering
                e.preventDefault();
                queryInput.value = e.key;
                openPanel();
            }
        });

        queryInput.addEventListener("input", function () {
            if (debounceTimer) clearTimeout(debounceTimer);
            debounceTimer = setTimeout(search, DEBOUNCE_MS);
        });

        queryInput.addEventListener("keydown", function (e) {
            var options = getOptions();
            if (e.key === "ArrowDown") {
                e.preventDefault();
                setActive(Math.min(activeIndex + 1, options.length - 1));
                if (activeIndex >= options.length - 3) loadPage(false);
            } else if (e.key === "ArrowUp") {
                e.preventDefault();
                setActive(Math.max(activeIndex - 1, 0));
            } else if (e.key === "Enter") {
                e.preventDefault();
                var opt = options[activeIndex];
                if (opt) selectOption(loadedItems[opt.dataset.value]);
            } else if (e.key === "Escape") {
                e.preventDefault();
                closePanel(true);
            } else if (e.key === "Tab") {
                closePanel(false);
            }
        });

        // Keep the focus in the filter box when clicking inside the panel
        panel.addEventListener("mousedown", function (e) {
            if (e.target !== queryInput && !e.target.closest("a")) e.preventDefault();
        });

        document.addEventListener("mousedown", function (e) {
            if (!root.contains(e.target)) closePanel(false);
        });

        if (clearBtn) {
            clearBtn.addEventListener("click", function (e) {
                e.stopPropagation();
                if (trigger.disabled) return;
                clearSelection();
                trigger.focus();
            });
        }

        showValue(hiddenInput.value ? root.dataset.selectedLabel || "" : "");
    }

    /** Initialize all the searchable selects of the page. */
    function initAll() {
        document.querySelectorAll(".searchable-select").forEach(initSearchableSelect);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initAll);
    } else {
        initAll();
    }

    window.initSearchableSelects = initAll;
})();
