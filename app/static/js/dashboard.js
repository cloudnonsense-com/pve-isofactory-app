// Dashboard functionality for profile management

// Make profile cards clickable
document.addEventListener('DOMContentLoaded', function() {
    document.querySelectorAll('.profile-card').forEach(card => {
        card.addEventListener('click', function() {
            const url = this.dataset.profileUrl;
            if (url) {
                window.location.href = url;
            }
        });
    });
});
