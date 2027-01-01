package org.telegram.owpengram;

import android.content.Context;
import android.content.Intent;
import android.net.Uri;

import org.telegram.messenger.FileLog;

/**
 * KuniGram virtual numbers ("+69 XXXXX") and Telegram bot deep-link configuration.
 *
 * Replace {@link #BOT_USERNAME} with your real @BotFather username (without '@').
 * The matching bot implementation lives in {@code kunigram-bot/} in this repository.
 */
public final class KuniGramConfig {

    /** Telegram bot username (without '@') used for free +69 numbers, Stars, and Premium. */
    public static final String BOT_USERNAME = "Kuni_GramBot";

    public static final String START_REGISTER = "register";
    public static final String START_STARS = "stars";
    public static final String START_PREMIUM = "premium";

    /** Virtual country metadata for +69 XXXXX KuniGram numbers (unassigned ISO-3166 code). */
    public static final String PHONE_ISO2 = "QK";
    public static final String PHONE_COUNTRY_CODE = "69";
    public static final int PHONE_SUBSCRIBER_LENGTH = 5;
    public static final int PHONE_FULL_LENGTH = PHONE_COUNTRY_CODE.length() + PHONE_SUBSCRIBER_LENGTH; // 7 digits
    public static final String PHONE_PATTERN = "XXXXX";
    public static final String DEFAULT_NAME = "KuniGram Numbers";
    public static final String FALLBACK_FLAG = "\uD83C\uDFF3";

    private KuniGramConfig() {
    }

    public static String botUrl(String startParam) {
        if (startParam == null || startParam.isEmpty()) {
            return "https://t.me/" + BOT_USERNAME;
        }
        return "https://t.me/" + BOT_USERNAME + "?start=" + Uri.encode(startParam);
    }

    /** Opens the KuniGram Telegram bot with an optional /start deep-link payload. */
    public static boolean openBot(Context context, String startParam) {
        if (context == null) {
            return false;
        }
        try {
            Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(botUrl(startParam)));
            if (!(context instanceof android.app.Activity)) {
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            }
            context.startActivity(intent);
            return true;
        } catch (Exception e) {
            FileLog.e(e);
            return false;
        }
    }

    public static boolean isCountry(String iso2) {
        return PHONE_ISO2.equalsIgnoreCase(iso2);
    }

    /**
     * True for a KuniGram +69 XXXXX number (exact 7 digits starting with "69").
     * Real ITU codes +690 (Tokelau), +691 (Micronesia), and +692 (Marshall Islands)
     * are longer or have different prefixes, so they are not matched.
     */
    public static boolean isPhone(String phone) {
        if (phone == null) {
            return false;
        }
        StringBuilder digits = new StringBuilder(PHONE_FULL_LENGTH + 1);
        for (int i = 0; i < phone.length(); i++) {
            char c = phone.charAt(i);
            if (c >= '0' && c <= '9') {
                digits.append(c);
                if (digits.length() > PHONE_FULL_LENGTH) {
                    return false;
                }
            }
        }
        return digits.length() == PHONE_FULL_LENGTH
                && digits.charAt(0) == '6'
                && digits.charAt(1) == '9';
    }

    /**
     * Formats "6912345" or "+6912345" as "+69 12345"; returns null for anything else.
     */
    public static String format(String stripped) {
        if (stripped == null) {
            return null;
        }
        String digits = stripped.startsWith("+") ? stripped.substring(1) : stripped;
        if (digits.length() != PHONE_FULL_LENGTH || !digits.startsWith(PHONE_COUNTRY_CODE)) {
            return null;
        }
        for (int i = 0; i < digits.length(); i++) {
            char c = digits.charAt(i);
            if (c < '0' || c > '9') {
                return null;
            }
        }
        return "+" + PHONE_COUNTRY_CODE + " " + digits.substring(PHONE_COUNTRY_CODE.length());
    }

    /** Display name for QK: prefers server default_name, else {@link #DEFAULT_NAME}. */
    public static String name(String serverDefaultName) {
        return serverDefaultName == null || serverDefaultName.isEmpty() ? DEFAULT_NAME : serverDefaultName;
    }
}
