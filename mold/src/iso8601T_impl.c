#include <stdio.h>
#include <string.h>
#include <ctype.h>
#include <stdlib.h>

int is_leap_year(int year) {
    return (year % 4 == 0 && (year % 100 != 0 || year % 400 == 0));
}

// Validate the date
int validate_date(int year, int month, int day) {
    if (month < 1 || month > 12) return 0;

    int days_in_month[] = {31, 28 + is_leap_year(year), 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    if (day < 1 || day > days_in_month[month - 1]) return 0;

    return 1;
}

// Validate the time
int validate_time(int hour, int minute, int second) {
    if (hour < 0 || hour > 23) return 0;
    if (minute < 0 || minute > 59) return 0;
    if (second < 0 || second > 59) return 0;

    return 1;
}

int is_digit(char c) {
    return c >= '0' && c <= '9';
}

static int has_digits(const char* text, size_t count) {
    for (size_t i = 0; i < count; ++i) {
        if (!is_digit(text[i])) return 0;
    }
    return 1;
}

static int validate_offset(const char* offset, size_t length, int extended) {
    size_t minute_index = extended ? 4 : 3;
    if (length != minute_index + 2) return 0;
    if (extended && offset[3] != ':') return 0;
    if (!has_digits(offset + 1, 2) || !has_digits(offset + minute_index, 2)) return 0;

    int hour = (offset[1] - '0') * 10 + (offset[2] - '0');
    int minute = (offset[minute_index] - '0') * 10 + (offset[minute_index + 1] - '0');
    return validate_time(hour, minute, 0);
}

int check_basic_format(const char* date_string) {
    size_t len = strlen(date_string);
    // Check every digit before atoi, which accepts partial numeric fields.
    if (len < 15 || date_string[8] != 'T' ||
        !has_digits(date_string, 8) || !has_digits(date_string + 9, 6)) return 0;

    char year_str[5], month_str[3], day_str[3], hour_str[3], minute_str[3], second_str[3];

    strncpy(year_str, date_string, 4); year_str[4] = '\0';
    strncpy(month_str, date_string + 4, 2); month_str[2] = '\0';
    strncpy(day_str, date_string + 6, 2); day_str[2] = '\0';
    strncpy(hour_str, date_string + 9, 2); hour_str[2] = '\0';
    strncpy(minute_str, date_string + 11, 2); minute_str[2] = '\0';
    strncpy(second_str, date_string + 13, 2); second_str[2] = '\0';

    int year = atoi(year_str), month = atoi(month_str), day = atoi(day_str);
    int hour = atoi(hour_str), minute = atoi(minute_str), second = atoi(second_str);

    if (!validate_date(year, month, day) || !validate_time(hour, minute, second)) return 0;

    // The basic form supports a fixed three-digit fraction.
    size_t index = 15;
    if (date_string[index] == '.') {
        if (len - index < 4 || !has_digits(date_string + index + 1, 3)) return 0;
        index += 4;
    }
    if (date_string[index] == 'Z') {
        return index + 1 == len;
    }
    if (date_string[index] == '+' || date_string[index] == '-') {
        return validate_offset(date_string + index, len - index, 0);
    }

    return index == len;
}

int check_extended_format(const char* date_string) {
    // Extended timestamps require YYYY-MM-DDTHH:MM. Seconds may carry
    // a fraction, and the time may end with Z or a signed HH:MM offset.
    size_t len = strlen(date_string);
    if (len < 16) return 0;

    // Check the date and required hour and minute fields before conversion.
    for (int i = 0; i < 4; ++i) {
        if (!is_digit(date_string[i])) return 0;
    }
    if (date_string[4] != '-') return 0;
    for (int i = 5; i < 7; ++i) {
        if (!is_digit(date_string[i])) return 0;
    }
    if (date_string[7] != '-') return 0;
    for (int i = 8; i < 10; ++i) {
        if (!is_digit(date_string[i])) return 0;
    }
    if (date_string[10] != 'T') return 0;
    for (int i = 11; i < 13; ++i) {
        if (!is_digit(date_string[i])) return 0;
    }
    if (date_string[13] != ':') return 0;
    for (int i = 14; i < 16; ++i) {
        if (!is_digit(date_string[i])) return 0;
    }

    char year_str[5], month_str[3], day_str[3], hour_str[3], minute_str[3];
    strncpy(year_str, date_string, 4); year_str[4] = '\0';
    strncpy(month_str, date_string + 5, 2); month_str[2] = '\0';
    strncpy(day_str, date_string + 8, 2); day_str[2] = '\0';
    strncpy(hour_str, date_string + 11, 2); hour_str[2] = '\0';
    strncpy(minute_str, date_string + 14, 2); minute_str[2] = '\0';

    int year = atoi(year_str), month = atoi(month_str), day = atoi(day_str);
    int hour = atoi(hour_str), minute = atoi(minute_str);

    if (!validate_date(year, month, day)) return 0;

    size_t index = 16;

    int second = 0;
    if (date_string[index] == ':') {
        if (len < 19) return 0;
        for (int i = 17; i < 19; ++i) {
            if (!is_digit(date_string[i])) return 0;
        }
        char second_str[3];
        strncpy(second_str, date_string + 17, 2); second_str[2] = '\0';
        second = atoi(second_str);
        if (!validate_time(hour, minute, second)) return 0;
        index = 19;

        if (date_string[index] == '.') {
            index++;
            if (!is_digit(date_string[index])) return 0;
            while (is_digit(date_string[index])) {
                index++;
            }
        }
    } else if (!validate_time(hour, minute, second)) {
        return 0;
    }

    if (date_string[index] == 'Z') {
        return index + 1 == len;
    }
    if (date_string[index] == '+' || date_string[index] == '-') {
        return validate_offset(date_string + index, len - index, 1);
    }

    return index == len;
}



int find_date_match(const char* date_string) {
    if (strchr(date_string, 'T')) {
        if (check_basic_format(date_string) || check_extended_format(date_string)) {
            return 1;
        }
    }
    return 0;
}

