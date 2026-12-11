int power(int b, int e) {
    int r = 1;
    for (int i = 0; i < e; i++) {
        r = r * b;
    }
    return r;
}
print(power(2, 10));
