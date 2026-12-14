/*
 * Carbon documentation version switcher.
 *
 * Published documentation is laid out by .teamcity/scripts/publish_docs_to_gh_pages.py as
 *   <component>/versions.json, <component>/latest/, <component>/<tag>/
 * The list is read at page load rather than baked into each build, so documentation published
 * for an older release still offers every release published after it.
 *
 * Without versions.json (a local build, or JavaScript disabled) the switcher stays hidden and the
 * "All versions" link in the sidebar is the way to reach other versions.
 */
(function () {
    "use strict";

    var LATEST = "latest";

    // The root of the version being viewed, e.g. https://host/scheduler/v1.5.0/
    function versionRoot() {
        var contentRoot = document.documentElement.dataset.content_root;
        if (contentRoot === undefined) {
            return null;
        }
        return new URL(contentRoot, window.location.href);
    }

    // The page being viewed, relative to its version root, e.g. "guides/basics.html".
    function pageWithinVersion(root) {
        var path = window.location.pathname;
        if (path.indexOf(root.pathname) !== 0) {
            return "";
        }
        return path.slice(root.pathname.length) + window.location.search + window.location.hash;
    }

    function lastSegment(url) {
        var parts = url.pathname.split("/").filter(Boolean);
        return parts.length ? decodeURIComponent(parts[parts.length - 1]) : "";
    }

    // Open the same page in another version, or that version's front page if the page is not there.
    function switchTo(componentRoot, version, page) {
        var versionUrl = new URL(encodeURIComponent(version) + "/", componentRoot);
        var target = new URL(page, versionUrl);
        if (!page) {
            window.location.assign(versionUrl.href);
            return;
        }
        fetch(target.href, { method: "HEAD" })
            .then(function (response) {
                window.location.assign(response.ok ? target.href : versionUrl.href);
            })
            .catch(function () {
                window.location.assign(versionUrl.href);
            });
    }

    function addOption(select, value, label, selected) {
        var option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        option.selected = selected;
        select.appendChild(option);
    }

    function showNotice(componentRoot, component, current, latest, versions, page) {
        var content = document.querySelector(".rst-content");
        if (!content || current === LATEST || current === latest) {
            return;
        }
        var newer = versions.indexOf(current) < versions.indexOf(latest);
        var notice = document.createElement("div");
        notice.className = "carbon-version-notice";
        notice.setAttribute("role", "note");
        notice.appendChild(document.createTextNode(
            "You are viewing the documentation for " + component + " " + current + ", " +
            (newer ? "a pre-release" : "an older release") + ". "));
        var link = document.createElement("a");
        link.href = new URL(LATEST + "/", componentRoot).href;
        link.textContent = "Go to the latest release (" + latest + ")";
        link.addEventListener("click", function (event) {
            event.preventDefault();
            switchTo(componentRoot, LATEST, page);
        });
        notice.appendChild(link);
        notice.appendChild(document.createTextNode("."));
        content.insertBefore(notice, content.firstChild);
    }

    function init() {
        var container = document.getElementById("carbon-version-switcher");
        var root = versionRoot();
        if (!container || !root) {
            return;
        }
        var current = lastSegment(root);
        var componentRoot = new URL("../", root);
        var page = pageWithinVersion(root);

        fetch(new URL("versions.json", componentRoot).href, { cache: "no-cache" })
            .then(function (response) {
                if (!response.ok) {
                    throw new Error("versions.json: HTTP " + response.status);
                }
                return response.json();
            })
            .then(function (data) {
                var versions = Array.isArray(data.versions) ? data.versions : [];
                var latest = data.latest;
                if (!latest || (current !== LATEST && versions.indexOf(current) === -1)) {
                    return; // Not a published layout (e.g. a local build).
                }

                var select = container.querySelector("select");
                addOption(select, LATEST, "latest (" + latest + ")", current === LATEST);
                versions.forEach(function (version) {
                    addOption(select, version, version, version === current);
                });
                select.addEventListener("change", function () {
                    select.disabled = true;
                    switchTo(componentRoot, select.value, page);
                });
                container.hidden = false;

                showNotice(componentRoot, data.component || "", current, latest, versions, page);
            })
            .catch(function () {
                // Leave the switcher hidden; the "All versions" link still works.
            });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
