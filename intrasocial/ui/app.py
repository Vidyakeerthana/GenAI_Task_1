"""Streamlit web interface for IntraSocial (LAN-Based Internal Social Media Platform)."""

from __future__ import annotations

from datetime import datetime
import hashlib
import html
import sys
from pathlib import Path

import streamlit as st

# Ensure project root is on sys.path when invoked via `streamlit run`
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from intrasocial import config
from intrasocial.api.client import AsyncIntraSocialClient, run_async
from intrasocial.crypto import (
    decrypt_direct_message,
    encrypt_direct_message,
    unlock_private_key,
)
from intrasocial.ui.styles import CUSTOM_CSS

st.set_page_config(
    page_title="Clubsta - Internal Network",
    layout="centered",
    initial_sidebar_state="collapsed",
)
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

NAV_SECTIONS = ["Feed", "Messages", "Directory", "Profile", "Integrations"]


def _format_timestamp(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return iso_str[:16]


def _initials(name: str) -> str:
    parts = [p for p in name.strip().split() if p]
    if not parts:
        return "U"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def _key_fingerprint(public_key_b64: str) -> str:
    if not public_key_b64:
        return "Unavailable"
    digest = hashlib.sha256(public_key_b64.encode("ascii")).hexdigest().upper()
    return ":".join(digest[i : i + 4] for i in range(0, 24, 4))


def _init_session() -> None:
    defaults = {
        "token": None,
        "user": None,
        "private_key": None,
        "feed_posts": [],
        "feed_offset": 0,
        "feed_has_more": False,
        "feed_category": "All",
        "feed_search": "",
        "users_cache": [],
        "integrations_cache": [],
        "open_comments_post_id": None,
        "active_section": "Feed",
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _logout() -> None:
    for key in (
        "token",
        "user",
        "private_key",
        "feed_posts",
        "feed_offset",
        "feed_has_more",
        "users_cache",
        "integrations_cache",
        "open_comments_post_id",
    ):
        st.session_state[key] = [] if isinstance(st.session_state.get(key), list) else None
    st.session_state["feed_offset"] = 0
    st.session_state["feed_has_more"] = False
    st.session_state["active_section"] = "Feed"


def _get_client() -> AsyncIntraSocialClient:
    return AsyncIntraSocialClient(base_url=config.API_BASE_URL, token=st.session_state.get("token"))


def _refresh_snapshot(reset_feed: bool = True) -> None:
    client = _get_client()
    limit = config.DEFAULT_FEED_BATCH_SIZE if reset_feed else max(
        config.DEFAULT_FEED_BATCH_SIZE, len(st.session_state["feed_posts"])
    )
    snapshot = run_async(
        client.fetch_workspace_snapshot(
            feed_limit=limit,
            feed_offset=0,
            category=st.session_state["feed_category"],
            search_query=st.session_state["feed_search"],
        )
    )
    st.session_state["user"] = snapshot["me"]
    st.session_state["feed_posts"] = snapshot["posts"]
    st.session_state["feed_has_more"] = snapshot["has_more"]
    st.session_state["feed_offset"] = snapshot["next_offset"]
    st.session_state["users_cache"] = snapshot["users"]
    st.session_state["integrations_cache"] = snapshot["integrations"]


def _render_masthead(subtitle: str, user: dict | None = None) -> None:
    right_html = ""
    if user:
        right_html = f"""
        <div class="masthead-user">
            <div><strong>{html.escape(user['display_name'])}</strong> (@{html.escape(user['username'])})</div>
            <div class="status-pill">E2EE ACTIVE // {html.escape(user['department'].upper())}</div>
        </div>
        """
    st.markdown(
        f"""
        <div class="masthead">
            <div>
                <h1 class="masthead-brand">Clubsta</h1>
                <p class="masthead-sub">{html.escape(subtitle)}</p>
            </div>
            {right_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_top_nav() -> str:
    cols = st.columns([1, 1, 1, 1, 1.15, 0.9])
    for idx, label in enumerate(NAV_SECTIONS):
        with cols[idx]:
            is_active = st.session_state["active_section"] == label
            btn_type = "primary" if is_active else "secondary"
            if st.button(label, key=f"nav_{label}", type=btn_type, use_container_width=True):
                st.session_state["active_section"] = label
                st.rerun()
    with cols[-1]:
        if st.button("Sign Out", key="nav_signout", use_container_width=True):
            _logout()
            st.rerun()
    return st.session_state["active_section"]


def _render_auth_view() -> None:
    _render_masthead("LAN-Based Internal Communication Platform")

    tab_login, tab_register = st.tabs(["Sign In", "Create Account"])

    with tab_login:
        with st.form("login_form", clear_on_submit=False):
            username = st.text_input("Username", placeholder="e.g. alex.chen")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign In", use_container_width=True)

        if submitted:
            if not username.strip() or not password:
                st.error("Please enter both username and password.")
                return
            try:
                client = AsyncIntraSocialClient(base_url=config.API_BASE_URL)
                res = run_async(client.login(username.strip(), password))
                bundle = res["key_bundle"]
                priv_key = unlock_private_key(
                    password,
                    bundle["encrypted_private_key"],
                    bundle["key_salt"],
                    bundle["key_nonce"],
                )
                st.session_state["token"] = res["access_token"]
                st.session_state["user"] = res["user"]
                st.session_state["private_key"] = priv_key
                _refresh_snapshot(reset_feed=True)
                st.rerun()
            except Exception as exc:
                st.error(f"Sign in failed: {exc}")

    with tab_register:
        with st.form("register_form", clear_on_submit=False):
            reg_username = st.text_input("Username", placeholder="3-32 chars (letters, digits, ., _, -)")
            reg_display = st.text_input("Full Name", placeholder="e.g. Alex Chen")
            reg_dept = st.text_input("Department", value="Engineering")
            reg_bio = st.text_area("Short Bio (Optional)", max_chars=250, height=70)
            reg_password = st.text_input("Password (min 6 chars)", type="password")
            reg_confirm = st.text_input("Confirm Password", type="password")
            reg_submit = st.form_submit_button("Register Account", use_container_width=True)

        if reg_submit:
            if reg_password != reg_confirm:
                st.error("Passwords do not match.")
                return
            try:
                client = AsyncIntraSocialClient(base_url=config.API_BASE_URL)
                res = run_async(
                    client.register(
                        username=reg_username.strip(),
                        password=reg_password,
                        display_name=reg_display.strip(),
                        department=reg_dept.strip(),
                        bio=reg_bio.strip(),
                    )
                )
                bundle = res["key_bundle"]
                priv_key = unlock_private_key(
                    reg_password,
                    bundle["encrypted_private_key"],
                    bundle["key_salt"],
                    bundle["key_nonce"],
                )
                st.session_state["token"] = res["access_token"]
                st.session_state["user"] = res["user"]
                st.session_state["private_key"] = priv_key
                _refresh_snapshot(reset_feed=True)
                st.rerun()
            except Exception as exc:
                st.error(f"Registration failed: {exc}")


def _render_feed_section() -> None:
    me = st.session_state["user"]
    client = _get_client()

    # Network Pulse strip
    member_count = len(st.session_state["users_cache"])
    loaded_count = len(st.session_state["feed_posts"])
    integ_count = len(st.session_state["integrations_cache"])
    st.markdown(
        f"""
        <div class="pulse-grid">
            <div class="pulse-card">
                <div class="pulse-label">LAN Members</div>
                <div class="pulse-value">{member_count}</div>
            </div>
            <div class="pulse-card">
                <div class="pulse-label">Feed Loaded</div>
                <div class="pulse-value">{loaded_count} Posts</div>
            </div>
            <div class="pulse-card">
                <div class="pulse-label">Integrations</div>
                <div class="pulse-value">{integ_count} Active</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.expander("Compose Update", expanded=False):
        with st.form("create_post_form", clear_on_submit=True):
            title = st.text_input("Headline", max_chars=140, placeholder="Concise update title")
            category = st.selectbox(
                "Channel",
                options=["Announcement", "Engineering", "Operations", "General", "Question"],
            )
            content = st.text_area("Body", max_chars=5000, height=110, placeholder="Share an update with your LAN team...")
            post_btn = st.form_submit_button("Publish Update", use_container_width=True)

        if post_btn:
            if not title.strip() or not content.strip():
                st.error("Headline and body cannot be empty.")
            else:
                try:
                    run_async(client.create_post(title.strip(), content.strip(), category))
                    _refresh_snapshot(reset_feed=True)
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not publish post: {exc}")

    col_cat, col_search, col_refresh = st.columns([2, 3, 1])
    cat_options = ["All", "Announcement", "Engineering", "Operations", "General", "Question", "Integration"]
    with col_cat:
        selected_cat = st.selectbox(
            "Filter",
            options=cat_options,
            index=cat_options.index(st.session_state["feed_category"])
            if st.session_state["feed_category"] in cat_options
            else 0,
            label_visibility="collapsed",
        )
    with col_search:
        search_text = st.text_input(
            "Search",
            value=st.session_state["feed_search"],
            placeholder="Search posts or authors...",
            label_visibility="collapsed",
        )
    with col_refresh:
        refresh_clicked = st.button("Sync", use_container_width=True)

    if (
        selected_cat != st.session_state["feed_category"]
        or search_text != st.session_state["feed_search"]
        or refresh_clicked
    ):
        st.session_state["feed_category"] = selected_cat
        st.session_state["feed_search"] = search_text
        _refresh_snapshot(reset_feed=True)
        st.rerun()

    posts = st.session_state["feed_posts"]
    if not posts:
        st.info("No posts match the current filter. Compose an update above to get started.")
        return

    for post in posts:
        author_name = post["author_display_name"] or post["author_username"]
        initials = html.escape(_initials(author_name))
        author_esc = html.escape(author_name)
        dept = html.escape(post.get("author_department") or "General")
        cat = html.escape(post["category"])
        cat_cls = "cat-tag cat-tag-accent" if post["category"] in ("Announcement", "Integration") else "cat-tag"
        created = _format_timestamp(post["created_at"])
        title_esc = html.escape(post["title"])
        body_esc = html.escape(post["content"])

        st.markdown(
            f"""
            <div class="editorial-card">
                <div class="card-header-row">
                    <div class="author-cluster">
                        <div class="monogram">{initials}</div>
                        <div>
                            <div class="author-name">{author_esc}</div>
                            <div class="author-dept">{dept}</div>
                        </div>
                    </div>
                    <div class="meta-right">
                        <span class="{cat_cls}">{cat}</span>
                        <span class="mono-time">{created}</span>
                    </div>
                </div>
                <div class="card-title">{title_esc}</div>
                <div class="card-body">{body_esc}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        c1, c2, c3 = st.columns([1.4, 1.8, 1.2])
        with c1:
            like_label = f"Endorsed ({post['likes']})" if post["liked_by_me"] else f"Endorse ({post['likes']})"
            if st.button(like_label, key=f"like_{post['id']}", use_container_width=True):
                try:
                    res = run_async(client.toggle_like(post["id"]))
                    post["likes"] = res["likes"]
                    post["liked_by_me"] = res["liked_by_me"]
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

        with c2:
            comment_label = f"Discussion ({post['comment_count']})"
            if st.button(comment_label, key=f"cmt_btn_{post['id']}", use_container_width=True):
                if st.session_state["open_comments_post_id"] == post["id"]:
                    st.session_state["open_comments_post_id"] = None
                else:
                    st.session_state["open_comments_post_id"] = post["id"]
                st.rerun()

        with c3:
            can_delete = post["author_id"] == me["id"] or me["role"] == "admin"
            if can_delete and st.button("Remove", key=f"del_{post['id']}", use_container_width=True):
                try:
                    run_async(client.delete_post(post["id"]))
                    _refresh_snapshot(reset_feed=False)
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

        if st.session_state["open_comments_post_id"] == post["id"]:
            try:
                comments = run_async(client.fetch_comments(post["id"]))
                if comments:
                    for cmt in comments:
                        st.markdown(
                            f"**{cmt['author_display_name']}** `{_format_timestamp(cmt['created_at'])}` — {cmt['content']}"
                        )
                else:
                    st.caption("No replies yet.")
            except Exception as exc:
                st.error(f"Failed to load comments: {exc}")

            with st.form(f"comment_form_{post['id']}", clear_on_submit=True):
                new_cmt = st.text_input("Reply", max_chars=1500, label_visibility="collapsed", placeholder="Write a reply...")
                if st.form_submit_button("Post Reply"):
                    if new_cmt.strip():
                        try:
                            run_async(client.add_comment(post["id"], new_cmt.strip()))
                            _refresh_snapshot(reset_feed=False)
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

    if st.session_state["feed_has_more"]:
        if st.button("Load Older Updates", use_container_width=True):
            try:
                next_page = run_async(
                    client.fetch_feed(
                        limit=config.DEFAULT_FEED_BATCH_SIZE,
                        offset=st.session_state["feed_offset"],
                        category=st.session_state["feed_category"],
                        search_query=st.session_state["feed_search"],
                    )
                )
                st.session_state["feed_posts"].extend(next_page["posts"])
                st.session_state["feed_has_more"] = next_page["has_more"]
                st.session_state["feed_offset"] = next_page["next_offset"]
                st.rerun()
            except Exception as exc:
                st.error(f"Failed to load more posts: {exc}")


def _render_messages_section() -> None:
    me = st.session_state["user"]
    priv_key = st.session_state.get("private_key")
    client = _get_client()

    st.markdown(
        """
        <div class="e2ee-strip">
            <strong>End-to-End Encrypted Channel:</strong> X25519 ECDH key exchange + AES-256-GCM. Messages are encrypted and decrypted exclusively on your device.
        </div>
        """,
        unsafe_allow_html=True,
    )

    peers = [u for u in st.session_state["users_cache"] if u["id"] != me["id"]]
    if not peers:
        st.info("No other users are registered on this LAN instance yet.")
        return

    peer_map = {f"{u['display_name']} (@{u['username']} - {u['department']})": u for u in peers}
    selected_label = st.selectbox("Recipient", options=list(peer_map.keys()))
    peer = peer_map[selected_label]

    col_info, col_refresh = st.columns([4, 1])
    with col_info:
        st.caption(f"Peer Public Key Fingerprint: {_key_fingerprint(peer['public_key'])}")
    with col_refresh:
        if st.button("Sync", key="msg_sync", use_container_width=True):
            st.rerun()

    try:
        messages = run_async(client.fetch_conversation(peer["id"]))
    except Exception as exc:
        st.error(f"Could not load conversation: {exc}")
        return

    if not messages:
        st.info("No encrypted messages in this thread yet.")
    else:
        for msg in messages:
            is_mine = msg["sender_id"] == me["id"]
            try:
                plaintext = decrypt_direct_message(
                    my_private_key_b64=priv_key,
                    peer_public_key_b64=peer["public_key"],
                    ciphertext_b64=msg["ciphertext"],
                    nonce_b64=msg["nonce"],
                )
            except Exception:
                plaintext = "[Unable to decrypt message with current key]"

            bubble_cls = "msg-mine" if is_mine else "msg-peer"
            sender_label = "You" if is_mine else peer["display_name"]
            body_esc = html.escape(plaintext)
            time_str = _format_timestamp(msg["created_at"])

            st.markdown(
                f"""
                <div class="msg-row">
                    <div class="msg-bubble {bubble_cls}">
                        <div class="msg-sender">{html.escape(sender_label)}</div>
                        <div>{body_esc}</div>
                        <div class="msg-time">{time_str}</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with st.form("send_e2ee_msg_form", clear_on_submit=True):
        msg_text = st.text_area("Encrypted Message", height=85, placeholder="Write a confidential message...")
        send_btn = st.form_submit_button("Encrypt and Send", use_container_width=True)

    if send_btn:
        if not msg_text.strip():
            st.error("Message cannot be empty.")
        else:
            try:
                ciphertext, nonce = encrypt_direct_message(
                    sender_private_key_b64=priv_key,
                    recipient_public_key_b64=peer["public_key"],
                    plaintext=msg_text.strip(),
                )
                run_async(client.send_encrypted_message(peer["id"], ciphertext, nonce))
                st.rerun()
            except Exception as exc:
                st.error(f"Failed to send encrypted message: {exc}")


def _render_directory_section() -> None:
    query = st.text_input("Search Directory", placeholder="Filter by name, username, or department...")
    users = st.session_state["users_cache"]
    if query.strip():
        q = query.strip().lower()
        users = [
            u
            for u in users
            if q in u["display_name"].lower()
            or q in u["username"].lower()
            or q in u["department"].lower()
        ]

    for u in users:
        initials = html.escape(_initials(u["display_name"]))
        st.markdown(
            f"""
            <div class="editorial-card">
                <div class="card-header-row">
                    <div class="author-cluster">
                        <div class="monogram">{initials}</div>
                        <div>
                            <div class="author-name">{html.escape(u['display_name'])}</div>
                            <div class="author-dept">@{html.escape(u['username'])}</div>
                        </div>
                    </div>
                    <div class="meta-right">
                        <span class="cat-tag">{html.escape(u['department'])}</span>
                        <span class="cat-tag cat-tag-accent">{html.escape(u['role'])}</span>
                    </div>
                </div>
                <div class="card-body">{html.escape(u['bio'] or 'No bio provided.')}</div>
                <div class="mono-time" style="margin-top:0.45rem;">KEY // {_key_fingerprint(u['public_key'])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_profile_section() -> None:
    me = st.session_state["user"]
    client = _get_client()

    st.markdown(
        f"""
        <div class="editorial-card">
            <div class="card-header-row">
                <div class="author-cluster">
                    <div class="monogram">{html.escape(_initials(me['display_name']))}</div>
                    <div>
                        <div class="author-name">{html.escape(me['display_name'])}</div>
                        <div class="author-dept">@{html.escape(me['username'])} // Role: {html.escape(me['role'].upper())}</div>
                    </div>
                </div>
            </div>
            <div class="mono-time">E2EE PUBLIC KEY // {_key_fingerprint(me['public_key'])}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.form("update_profile_form"):
        display_name = st.text_input("Display Name", value=me["display_name"])
        department = st.text_input("Department", value=me["department"])
        bio = st.text_area("Bio", value=me["bio"], max_chars=300, height=90)
        save_btn = st.form_submit_button("Save Profile", use_container_width=True)

    if save_btn:
        try:
            res = run_async(client.update_profile(display_name.strip(), department.strip(), bio.strip()))
            st.session_state["user"] = res["user"]
            _refresh_snapshot(reset_feed=False)
            st.success("Profile updated.")
        except Exception as exc:
            st.error(f"Update failed: {exc}")


def _render_integrations_section() -> None:
    client = _get_client()
    st.caption("Connect internal services (CI/CD, monitoring, or LAN tools) to publish updates directly to the feed.")

    with st.expander("Register Integration", expanded=False):
        with st.form("register_integration_form", clear_on_submit=True):
            name = st.text_input("Integration Name", placeholder="e.g. BuildServer")
            source_type = st.selectbox("Source Type", ["webhook", "ci-cd", "monitoring", "rss-bridge"])
            endpoint_url = st.text_input("Endpoint URL (Optional)", placeholder="http://192.168.1.50:9000/hook")
            if st.form_submit_button("Register Integration", use_container_width=True):
                if name.strip():
                    try:
                        run_async(client.register_integration(name.strip(), source_type, endpoint_url.strip()))
                        _refresh_snapshot(reset_feed=False)
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with st.expander("Send Webhook Event", expanded=True):
        with st.form("trigger_webhook_form", clear_on_submit=True):
            integrations = st.session_state["integrations_cache"]
            names = [i["name"] for i in integrations] or ["SystemWebhook"]
            chosen_name = st.selectbox("Target Integration", options=names)
            title = st.text_input("Event Title", placeholder="e.g. Nightly Build Passed")
            content = st.text_area("Event Details", height=80, placeholder="Build #142 completed on LAN runner.")
            if st.form_submit_button("Publish Event to Feed", use_container_width=True):
                if title.strip() and content.strip():
                    try:
                        run_async(client.trigger_webhook(chosen_name, title.strip(), content.strip()))
                        _refresh_snapshot(reset_feed=True)
                        st.success("Webhook event published to the main feed.")
                    except Exception as exc:
                        st.error(str(exc))

    if st.session_state["integrations_cache"]:
        for item in st.session_state["integrations_cache"]:
            st.markdown(
                f"""
                <div class="editorial-card">
                    <div class="card-header-row">
                        <div class="author-name">{html.escape(item['name'])}</div>
                        <div class="meta-right">
                            <span class="cat-tag">{html.escape(item['source_type'])}</span>
                            <span class="cat-tag cat-tag-accent">{html.escape(item['status'])}</span>
                        </div>
                    </div>
                    <div class="mono-time">ENDPOINT // {html.escape(item['endpoint_url'] or 'Internal Webhook')}</div>
                    <div class="mono-time">LAST EVENT // {html.escape(item['last_payload'] or 'None')}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def main() -> None:
    _init_session()

    if not st.session_state["token"] or not st.session_state["user"]:
        _render_auth_view()
        return

    me = st.session_state["user"]
    _render_masthead("Internal LAN Workspace", user=me)
    section = _render_top_nav()

    if section == "Feed":
        _render_feed_section()
    elif section == "Messages":
        _render_messages_section()
    elif section == "Directory":
        _render_directory_section()
    elif section == "Profile":
        _render_profile_section()
    elif section == "Integrations":
        _render_integrations_section()


if __name__ == "__main__":
    main()
