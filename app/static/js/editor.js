/**
 * Memoria — Editor JS
 * Initializes EasyMDE and handles save/publish/image upload.
 */

let easyMDE;
let saveTimeout;
let isDirty = false;

document.addEventListener('DOMContentLoaded', () => {
    initEditor();
    initImageUpload();
    initMetaCounter();
    initAutosave();
});


function initEditor() {
    const el = document.getElementById('editor');
    if (!el) return;

    easyMDE = new EasyMDE({
        element: el,
        spellChecker: false,
        autosave: {
            enabled: true,
            uniqueId: `memoria-post-${window.MEMORIA_POST.id}`,
            delay: 5000,
        },
        placeholder: 'Start writing your post...',
        toolbar: [
            'bold', 'italic', 'heading', '|',
            'quote', 'unordered-list', 'ordered-list', '|',
            'link', 'image', 'horizontal-rule', '|',
            'code', 'table', '|',
            'preview', 'side-by-side', 'fullscreen', '|',
            {
                name: 'ai-reformat',
                action: reformatWithAI,
                className: 'fa fa-magic',
                title: 'Reformat with AI',
            },
        ],
        sideBySideFullscreen: false,
        status: ['lines', 'words', 'cursor'],
    });

    // Track changes
    easyMDE.codemirror.on('change', () => {
        isDirty = true;
        updateSaveStatus('Unsaved');
    });
}


function initImageUpload() {
    const input = document.getElementById('image-upload');
    if (!input) return;

    input.addEventListener('change', async () => {
        if (!input.files.length) return;

        const file = input.files[0];
        const formData = new FormData();
        formData.append('image', file);

        const progress = document.getElementById('upload-progress');
        progress.style.display = 'block';
        progress.textContent = 'Uploading...';

        try {
            const headers = {};
            if (window.MEMORIA_POST.csrfToken) {
                headers['X-CSRFToken'] = window.MEMORIA_POST.csrfToken;
            }

            const resp = await fetch(`/admin/upload-image/${window.MEMORIA_POST.id}`, {
                method: 'POST',
                body: formData,
                headers: headers,
            });

            const data = await resp.json();

            if (data.success && data.markdown) {
                // Insert image markdown at cursor
                const cursor = easyMDE.codemirror.getCursor();
                easyMDE.codemirror.replaceRange(
                    '\n' + data.markdown + '\n',
                    cursor
                );

                // Add thumbnail to gallery
                if (data.image) {
                    addImageToGallery(data.image);
                }

                progress.textContent = 'Uploaded!';
            } else {
                progress.textContent = data.error || 'Upload failed.';
            }
        } catch (err) {
            progress.textContent = 'Upload failed: ' + err.message;
        }

        setTimeout(() => { progress.style.display = 'none'; }, 3000);
        input.value = '';
    });
}


function initMetaCounter() {
    const metaInput = document.getElementById('post-meta');
    const counter = document.getElementById('meta-count');
    if (!metaInput || !counter) return;

    const update = () => {
        counter.textContent = `${metaInput.value.length}/160`;
    };
    metaInput.addEventListener('input', update);
    update();
}


function initAutosave() {
    // Auto-save every 30 seconds if dirty
    setInterval(() => {
        if (isDirty) savePost(true);
    }, 30000);

    // Warn before leaving with unsaved changes
    window.addEventListener('beforeunload', (e) => {
        if (isDirty) {
            e.preventDefault();
            e.returnValue = '';
        }
    });
}


function getPostData() {
    return {
        title: document.getElementById('post-title')?.value || '',
        slug: document.getElementById('post-slug')?.value || '',
        markdown_content: easyMDE ? easyMDE.value() : '',
        excerpt: document.getElementById('post-excerpt')?.value || '',
        tags: (document.getElementById('post-tags')?.value || '')
            .split(',')
            .map(t => t.trim())
            .filter(Boolean),
        meta_description: document.getElementById('post-meta')?.value || '',
        og_image_url: document.getElementById('post-og-image')?.value || '',
    };
}


async function savePost(silent = false) {
    updateSaveStatus('Saving...');

    const data = getPostData();

    try {
        const resp = await fetch(`/api/posts/${window.MEMORIA_POST.id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data),
        });

        if (resp.ok) {
            isDirty = false;
            updateSaveStatus('Saved');
            if (!silent) showToast('Post saved', 'success');
        } else {
            const err = await resp.json();
            updateSaveStatus('Save failed');
            if (!silent) showToast(err.error || 'Save failed', 'error');
        }
    } catch (err) {
        updateSaveStatus('Save failed');
        if (!silent) showToast('Network error', 'error');
    }
}


async function publishPost() {
    const currentStatus = window.MEMORIA_POST.status;
    const newStatus = currentStatus === 'published' ? 'draft' : 'published';

    // Save first
    await savePost(true);

    try {
        const resp = await fetch(`/api/posts/${window.MEMORIA_POST.id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: newStatus }),
        });

        if (resp.ok) {
            window.MEMORIA_POST.status = newStatus;
            const btn = document.getElementById('publish-btn');
            btn.textContent = newStatus === 'published' ? 'Unpublish' : 'Publish';
            showToast(newStatus === 'published' ? 'Post published' : 'Post unpublished', 'success');
        } else {
            showToast('Failed to update status', 'error');
        }
    } catch (err) {
        showToast('Network error', 'error');
    }
}


async function reformatWithAI() {
    if (!confirm('Rewrite this post with AI? The content will be improved while preserving all factual information.')) {
        return;
    }

    // Save current content first
    await savePost(true);

    updateSaveStatus('Reformatting...');

    try {
        const resp = await fetch(`/api/posts/${window.MEMORIA_POST.id}/reformat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
        });

        if (resp.ok) {
            const result = await resp.json();
            const data = result.data;

            // Update editor content
            if (data.markdown_content) {
                easyMDE.value(data.markdown_content);
            }

            // Update sidebar metadata
            if (data.excerpt) {
                document.getElementById('post-excerpt').value = data.excerpt;
            }
            if (data.meta_description) {
                document.getElementById('post-meta').value = data.meta_description;
            }
            if (data.tags && data.tags.length) {
                document.getElementById('post-tags').value = data.tags.join(', ');
            }

            isDirty = false;
            updateSaveStatus('Saved');
            showToast('Post reformatted with AI', 'success');
        } else {
            const err = await resp.json();
            showToast(err.error || 'Reformat failed', 'error');
            updateSaveStatus('Saved');
        }
    } catch (err) {
        showToast('Failed to reformat: ' + err.message, 'error');
        updateSaveStatus('Saved');
    }
}


function insertImage(alt, url) {
    if (!easyMDE) return;
    const cursor = easyMDE.codemirror.getCursor();
    easyMDE.codemirror.replaceRange(
        `\n![${alt}](${url})\n`,
        cursor
    );
    isDirty = true;
    updateSaveStatus('Unsaved');
}


function addImageToGallery(img) {
    const gallery = document.getElementById('image-gallery');
    if (!gallery) return;

    // Remove "no images" placeholder
    const empty = gallery.querySelector('.empty-hint');
    if (empty) empty.remove();

    const thumb = document.createElement('div');
    thumb.className = 'image-thumb';
    thumb.setAttribute('role', 'listitem');
    thumb.setAttribute('title', 'Click to insert');
    thumb.onclick = () => insertImage(img.alt_text || 'image', img.public_url);
    thumb.innerHTML = `
        <img src="${img.public_url}" alt="${img.alt_text || 'Post image'}" loading="lazy" width="140" height="80">
        <span class="image-caption">${(img.caption || '').substring(0, 40)}</span>
    `;
    gallery.appendChild(thumb);
}


function updateSaveStatus(text) {
    const el = document.getElementById('save-status');
    if (!el) return;
    el.textContent = text;
    el.className = 'save-status' +
        (text === 'Saved' ? ' saved' : '') +
        (text.includes('Saving') || text.includes('Reformatting') ? ' saving' : '');
}


function showToast(message, type = 'info') {
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.setAttribute('role', 'status');
    toast.textContent = message;
    document.body.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transition = 'opacity 0.25s ease';
        setTimeout(() => toast.remove(), 250);
    }, 3000);
}
